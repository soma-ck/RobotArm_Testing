#include "stepper.h"
#include "esp_log.h"
#include "esp_rom_sys.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_timer.h"
#include <math.h>
#include <stdlib.h>

static const char *TAG = "STEPPER";

esp_err_t stepper_init(stepper_t *stepper, gpio_num_t step_pin, gpio_num_t dir_pin, gpio_num_t limit_pin) {
    stepper->step_pin = step_pin;
    stepper->dir_pin = dir_pin;
    stepper->limit_pin = limit_pin;
    
    stepper->steps_per_rev = 800.0;
    stepper->reduction_ratio = 18.0;
    stepper->steps_per_degree = (stepper->steps_per_rev * stepper->reduction_ratio) / 360.0;
    
    stepper->current_position = 0;
    stepper->target_position = 0;
    stepper->max_speed = 1000.0;
    stepper->acceleration = 500.0;
    stepper->current_speed = 0.0;
    stepper->state = STEPPER_IDLE;
    
    // Initialize microsecond timing
    stepper->last_step_time_us = 0;
    stepper->step_interval_us = 0;
    stepper->last_update_time_us = 0;
    
    // Initialize direction tracking - match initial DIR pin LOW
    stepper->last_direction = -1;  // Match initial DIR pin state (LOW = negative)
    
    // Set default timing parameters (microseconds)
    stepper->step_pulse_width_us = 10;  // 10μs pulse width
    stepper->dir_setup_time_us = 5;     // 5μs DIR setup time
    
    // Initialize limit switch debouncing
    stepper->last_limit_check_us = esp_timer_get_time();  // Initialize with current time
    stepper->limit_state = false;
    stepper->homed_flag = false;
    
    // Initialize homing state
    stepper->homing_phase = HOMING_APPROACH;
    stepper->backoff_target = 0;
    
    gpio_config_t io_conf = {};
    
    // Configure step and direction pins as outputs
    io_conf.intr_type = GPIO_INTR_DISABLE;
    io_conf.mode = GPIO_MODE_OUTPUT;
    io_conf.pin_bit_mask = (1ULL << step_pin) | (1ULL << dir_pin);
    io_conf.pull_down_en = 0;
    io_conf.pull_up_en = 0;
    gpio_config(&io_conf);
    
    // Configure limit pin as input with pullup
    io_conf.mode = GPIO_MODE_INPUT;
    io_conf.pin_bit_mask = (1ULL << limit_pin);
    io_conf.pull_up_en = 1;
    gpio_config(&io_conf);
    
    gpio_set_level(step_pin, 0);
    gpio_set_level(dir_pin, 0);
    
    ESP_LOGI(TAG, "Stepper initialized: STEP:%d DIR:%d LIMIT:%d", step_pin, dir_pin, limit_pin);
    return ESP_OK;
}

void stepper_set_steps_per_rev(stepper_t *stepper, float steps_per_rev) {
    stepper->steps_per_rev = steps_per_rev;
    stepper->steps_per_degree = (stepper->steps_per_rev * stepper->reduction_ratio) / 360.0;
}

void stepper_set_reduction(stepper_t *stepper, float reduction) {
    stepper->reduction_ratio = reduction;
    stepper->steps_per_degree = (stepper->steps_per_rev * stepper->reduction_ratio) / 360.0;
}

void stepper_set_max_speed(stepper_t *stepper, float max_speed) {
    stepper->max_speed = max_speed;
}

void stepper_set_acceleration(stepper_t *stepper, float acceleration) {
    stepper->acceleration = acceleration;
}

void stepper_set_step_pulse_width(stepper_t *stepper, uint32_t width_us) {
    stepper->step_pulse_width_us = width_us;
}

void stepper_set_dir_setup_time(stepper_t *stepper, uint32_t setup_us) {
    stepper->dir_setup_time_us = setup_us;
}

esp_err_t stepper_move_to_angle(stepper_t *stepper, float angle) {
    if (stepper->state == STEPPER_MOVING || stepper->state == STEPPER_HOMING) {
        ESP_LOGW(TAG, "Motor already moving");
        return ESP_ERR_INVALID_STATE;
    }
    
    stepper->target_position = lroundf(angle * stepper->steps_per_degree);
    stepper->state = STEPPER_MOVING;
    
    // Reset timing for clean state entry
    stepper->last_update_time_us = 0;
    
    // Determine initial direction
    int direction = (stepper->target_position > stepper->current_position) ? 1 : -1;
    
    // Set direction with setup time
    if (direction != stepper->last_direction) {
        gpio_set_level(stepper->dir_pin, direction > 0 ? 1 : 0);
        esp_rom_delay_us(stepper->dir_setup_time_us);
        stepper->last_direction = direction;
    }
    
    ESP_LOGI(TAG, "Moving to angle %.1f° (target pos: %ld)", angle, stepper->target_position);
    return ESP_OK;
}

esp_err_t stepper_home(stepper_t *stepper) {
    if (stepper->state == STEPPER_MOVING || stepper->state == STEPPER_HOMING) {
        ESP_LOGW(TAG, "Motor already moving");
        return ESP_ERR_INVALID_STATE;
    }
    
    stepper->state = STEPPER_HOMING;
    stepper->current_speed = 0.0;  // Start from zero for smooth acceleration
    stepper->homed_flag = false;
    
    // Reset homing state for fresh start
    stepper->homing_phase = HOMING_APPROACH;
    stepper->backoff_target = 0;
    
    // Reset timing for clean state entry
    stepper->last_step_time_us = esp_timer_get_time();
    stepper->last_update_time_us = 0;
    
    // Set direction towards limit switch (positive direction)
    int direction = 1;
    if (direction != stepper->last_direction) {
        gpio_set_level(stepper->dir_pin, 1);
        esp_rom_delay_us(stepper->dir_setup_time_us);
        stepper->last_direction = direction;
    }
    
    ESP_LOGI(TAG, "Homing started");
    return ESP_OK;
}

void stepper_stop(stepper_t *stepper) {
    stepper->state = STEPPER_IDLE;
    stepper->current_speed = 0.0;
    stepper->target_position = stepper->current_position;
    ESP_LOGI(TAG, "Motor stopped");
}

bool stepper_is_at_limit(stepper_t *stepper) {
    int64_t current_time = esp_timer_get_time();
    bool current_reading = gpio_get_level(stepper->limit_pin) == 0;  // LOW = pressed
    
    // Simple debouncing - only update state if reading is stable for 1ms
    if (current_reading != stepper->limit_state) {
        if (current_time - stepper->last_limit_check_us > 1000) { // 1ms debounce
            stepper->limit_state = current_reading;
            stepper->last_limit_check_us = current_time;
        }
    } else {
        stepper->last_limit_check_us = current_time;
    }
    
    return stepper->limit_state;
}

bool stepper_is_homed(stepper_t *stepper) {
    return stepper->homed_flag;
}

void stepper_run(stepper_t *stepper) {
    int64_t current_time = esp_timer_get_time();  // Microsecond precision
    
    if (stepper->state == STEPPER_IDLE) {
        return;
    }
    
    if (stepper->state == STEPPER_HOMING) {
        // Calculate actual dt from last update (in seconds) for smooth acceleration
        if (stepper->last_update_time_us == 0) stepper->last_update_time_us = current_time;
        float dt = (current_time - stepper->last_update_time_us) / 1000000.0f;
        if (dt > 0.010f) dt = 0.010f;  // Clamp dt
        stepper->last_update_time_us = current_time;
        
        if (stepper->homing_phase == HOMING_APPROACH) {
            // Smooth acceleration to approach speed
            float target_speed = 400.0;  // Target approach speed
            if (stepper->current_speed < target_speed) {
                stepper->current_speed += stepper->acceleration * dt;
                if (stepper->current_speed > target_speed) stepper->current_speed = target_speed;
            }
            
            if (stepper_is_at_limit(stepper)) {
                // Hit the limit, start backing off
                stepper->homing_phase = HOMING_BACKOFF;
                stepper->backoff_target = stepper->current_position - 100;  // Back off 100 steps (negative)
                
                // Change direction for backoff (negative direction)
                int direction = -1;
                if (direction != stepper->last_direction) {
                    gpio_set_level(stepper->dir_pin, 0);
                    esp_rom_delay_us(stepper->dir_setup_time_us);
                    stepper->last_direction = direction;
                }
                
                ESP_LOGI(TAG, "Hit limit, backing off...");
            }
        } else if (stepper->homing_phase == HOMING_BACKOFF) {
            // Smooth acceleration to backoff speed
            float target_speed = 200.0;  // Target backoff speed
            if (stepper->current_speed < target_speed) {
                stepper->current_speed += stepper->acceleration * dt;
                if (stepper->current_speed > target_speed) stepper->current_speed = target_speed;
            }
            if (stepper->current_position <= stepper->backoff_target) {
                // Finished backing off, start slow approach
                stepper->homing_phase = HOMING_SLOW_APPROACH;
                stepper->current_speed = 0.0;  // Start slow approach from zero for smoothness
                
                // Change direction back for slow approach (positive direction)
                int direction = 1;
                if (direction != stepper->last_direction) {
                    gpio_set_level(stepper->dir_pin, 1);
                    esp_rom_delay_us(stepper->dir_setup_time_us);
                    stepper->last_direction = direction;
                }
                
                ESP_LOGI(TAG, "Backoff complete, slow approach...");
            }
        } else if (stepper->homing_phase == HOMING_SLOW_APPROACH) {
            // Slow final approach
            stepper->current_speed = 50.0;
            if (stepper_is_at_limit(stepper)) {
                // Final homing complete
                stepper->current_position = 0;
                stepper->target_position = 0;
                stepper->state = STEPPER_IDLE;
                stepper->current_speed = 0.0;
                stepper->homed_flag = true;
                ESP_LOGI(TAG, "Precision homing complete");
                return;
            }
        }
        
        // Guard against zero or tiny speeds before division
        if (stepper->current_speed < 1.0f) {
            stepper->current_speed = 1.0f;
        }
        
        // Calculate step interval in microseconds with minimum clamp
        stepper->step_interval_us = (uint32_t)(1000000.0f / stepper->current_speed);
        if (stepper->step_interval_us < 50) {  // Minimum 50μs between steps
            stepper->step_interval_us = 50;
        }
        
        if (current_time - stepper->last_step_time_us >= stepper->step_interval_us) {
            gpio_set_level(stepper->step_pin, 1);
            esp_rom_delay_us(stepper->step_pulse_width_us);
            gpio_set_level(stepper->step_pin, 0);
            
            // Move based on homing phase
            if (stepper->homing_phase == HOMING_APPROACH || stepper->homing_phase == HOMING_SLOW_APPROACH) {
                stepper->current_position++;  // Towards limit switch (positive)
            } else {
                stepper->current_position--;  // Away from limit switch (negative)
            }
            
            stepper->last_step_time_us = current_time;
        }
        return;
    }
    
    if (stepper->state == STEPPER_MOVING) {
        long distance_to_go = stepper->target_position - stepper->current_position;
        
        if (distance_to_go == 0) {
            stepper->state = STEPPER_IDLE;
            stepper->current_speed = 0.0;
            ESP_LOGI(TAG, "Move complete at position %ld", stepper->current_position);
            return;
        }
        
        // Check for unexpected limit switch hit during movement
        if (distance_to_go < 0 && stepper_is_at_limit(stepper)) {
            stepper->state = STEPPER_ERROR;
            stepper->current_speed = 0.0;
            ESP_LOGE(TAG, "Unexpected limit switch hit during move - stopping");
            return;
        }
        
        // Calculate actual dt from last update (in seconds)
        if (stepper->last_update_time_us == 0) stepper->last_update_time_us = current_time;
        float dt = (current_time - stepper->last_update_time_us) / 1000000.0f;  // Convert to seconds
        
        // Clamp dt to prevent speed spikes after long delays (max 10ms)
        if (dt > 0.010f) dt = 0.010f;
        
        stepper->last_update_time_us = current_time;
        
        // Proper acceleration/deceleration profile using v² = 2as
        float distance_to_stop = (stepper->current_speed * stepper->current_speed) / (2.0f * stepper->acceleration);
        
        if (labs(distance_to_go) <= (long)distance_to_stop) {
            // Decelerate - let speed go to zero naturally
            stepper->current_speed -= stepper->acceleration * dt;
            if (stepper->current_speed < 0.0f) stepper->current_speed = 0.0f;
        } else {
            // Accelerate
            stepper->current_speed += stepper->acceleration * dt;
            if (stepper->current_speed > stepper->max_speed) stepper->current_speed = stepper->max_speed;
        }
        
        // Handle direction changes during movement
        int current_direction = (distance_to_go > 0) ? 1 : -1;
        if (current_direction != stepper->last_direction) {
            gpio_set_level(stepper->dir_pin, current_direction > 0 ? 1 : 0);
            esp_rom_delay_us(stepper->dir_setup_time_us);
            stepper->last_direction = current_direction;
            // Skip stepping in this cycle to ensure DIR setup time
            stepper->last_step_time_us = current_time;
            return;  // Exit early to enforce DIR setup time before next step
        }
        
        // Skip stepping if speed is too low (essentially stopped)
        if (stepper->current_speed < 1.0f) {
            stepper->current_speed = 0.0f;
            return;
        }
        
        // Calculate step interval in microseconds
        stepper->step_interval_us = (uint32_t)(1000000.0f / stepper->current_speed);
        
        // Ensure minimum step interval (prevent too-fast stepping)
        if (stepper->step_interval_us < 50) {  // Minimum 50μs between steps
            stepper->step_interval_us = 50;
        }
        
        if (current_time - stepper->last_step_time_us >= stepper->step_interval_us) {
            gpio_set_level(stepper->step_pin, 1);
            esp_rom_delay_us(stepper->step_pulse_width_us);
            gpio_set_level(stepper->step_pin, 0);
            
            // Update position based on current direction
            stepper->current_position += current_direction;
            stepper->last_step_time_us = current_time;
        }
    }
}

float stepper_get_current_angle(stepper_t *stepper) {
    return (float)stepper->current_position / stepper->steps_per_degree;
}

stepper_state_t stepper_get_state(stepper_t *stepper) {
    return stepper->state;
}