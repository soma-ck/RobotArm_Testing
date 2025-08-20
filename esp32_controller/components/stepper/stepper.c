#include "stepper.h"
#include "esp_log.h"
#include "esp_rom_sys.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <math.h>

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
    stepper->last_step_time = 0;
    stepper->step_interval = 0;
    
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

esp_err_t stepper_move_to_angle(stepper_t *stepper, float angle) {
    if (stepper->state == STEPPER_MOVING || stepper->state == STEPPER_HOMING) {
        ESP_LOGW(TAG, "Motor already moving");
        return ESP_ERR_INVALID_STATE;
    }
    
    stepper->target_position = (long)(angle * stepper->steps_per_degree);
    stepper->state = STEPPER_MOVING;
    
    // Set direction
    if (stepper->target_position > stepper->current_position) {
        gpio_set_level(stepper->dir_pin, 1);
    } else {
        gpio_set_level(stepper->dir_pin, 0);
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
    stepper->current_speed = 400.0;  // Constant homing speed
    gpio_set_level(stepper->dir_pin, 0);  // Direction towards limit switch
    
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
    return gpio_get_level(stepper->limit_pin) == 0;  // LOW = pressed
}

void stepper_run(stepper_t *stepper) {
    TickType_t current_time = xTaskGetTickCount();
    
    if (stepper->state == STEPPER_IDLE) {
        return;
    }
    
    if (stepper->state == STEPPER_HOMING) {
        if (stepper_is_at_limit(stepper)) {
            stepper->current_position = 0;
            stepper->target_position = 0;
            stepper->state = STEPPER_IDLE;
            stepper->current_speed = 0.0;
            ESP_LOGI(TAG, "Homing complete");
            return;
        }
        
        stepper->step_interval = pdMS_TO_TICKS(1000.0 / stepper->current_speed);
        
        if (current_time - stepper->last_step_time >= stepper->step_interval) {
            gpio_set_level(stepper->step_pin, 1);
            esp_rom_delay_us(2);
            gpio_set_level(stepper->step_pin, 0);
            stepper->current_position--;
            stepper->last_step_time = current_time;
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
        
        // Simple acceleration/deceleration profile
        long steps_to_stop = (long)(stepper->current_speed * stepper->current_speed / (2.0 * stepper->acceleration));
        
        if (abs(distance_to_go) <= steps_to_stop) {
            // Decelerate
            stepper->current_speed -= stepper->acceleration * 0.001;  // Assuming 1ms loop
            if (stepper->current_speed < 100.0) stepper->current_speed = 100.0;
        } else {
            // Accelerate
            stepper->current_speed += stepper->acceleration * 0.001;
            if (stepper->current_speed > stepper->max_speed) stepper->current_speed = stepper->max_speed;
        }
        
        stepper->step_interval = pdMS_TO_TICKS(1000.0 / stepper->current_speed);
        
        if (current_time - stepper->last_step_time >= stepper->step_interval) {
            gpio_set_level(stepper->step_pin, 1);
            esp_rom_delay_us(2);
            gpio_set_level(stepper->step_pin, 0);
            
            if (distance_to_go > 0) {
                stepper->current_position++;
            } else {
                stepper->current_position--;
            }
            
            stepper->last_step_time = current_time;
        }
    }
}

float stepper_get_current_angle(stepper_t *stepper) {
    return (float)stepper->current_position / stepper->steps_per_degree;
}

stepper_state_t stepper_get_state(stepper_t *stepper) {
    return stepper->state;
}