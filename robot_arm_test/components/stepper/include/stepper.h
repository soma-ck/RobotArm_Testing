#ifndef STEPPER_H
#define STEPPER_H

#include "driver/gpio.h"
#include "esp_err.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_timer.h"
#include "esp_rom_sys.h"
#include <stdbool.h>

typedef enum {
    STEPPER_IDLE,
    STEPPER_MOVING,
    STEPPER_HOMING,
    STEPPER_ERROR
} stepper_state_t;

typedef enum {
    HOMING_APPROACH,
    HOMING_BACKOFF,
    HOMING_SLOW_APPROACH,
    HOMING_IDLE
} homing_phase_t;

typedef struct {
    gpio_num_t step_pin;
    gpio_num_t dir_pin;
    gpio_num_t limit_pin;
    
    float steps_per_rev;
    float reduction_ratio;
    float steps_per_degree;
    
    long current_position;
    long target_position;
    
    float max_speed;
    float acceleration;
    float current_speed;
    
    stepper_state_t state;
    
    // New microsecond timing fields
    int64_t last_step_time_us;
    uint32_t step_interval_us;
    int64_t last_update_time_us;  // Per-instance timing for acceleration calculations
    
    // Direction tracking
    int last_direction;
    
    // Configurable timing parameters (microseconds)
    uint32_t step_pulse_width_us;
    uint32_t dir_setup_time_us;
    
    // Limit switch debouncing
    int64_t last_limit_check_us;
    bool limit_state;
    bool homed_flag;
    
    // Homing state management
    homing_phase_t homing_phase;
    long backoff_target;
} stepper_t;

esp_err_t stepper_init(stepper_t *stepper, gpio_num_t step_pin, gpio_num_t dir_pin, gpio_num_t limit_pin);
void stepper_set_steps_per_rev(stepper_t *stepper, float steps_per_rev);
void stepper_set_reduction(stepper_t *stepper, float reduction);
void stepper_set_max_speed(stepper_t *stepper, float max_speed);
void stepper_set_acceleration(stepper_t *stepper, float acceleration);
void stepper_set_step_pulse_width(stepper_t *stepper, uint32_t width_us);
void stepper_set_dir_setup_time(stepper_t *stepper, uint32_t setup_us);

esp_err_t stepper_move_to_angle(stepper_t *stepper, float angle);
esp_err_t stepper_home(stepper_t *stepper);
void stepper_stop(stepper_t *stepper);
void stepper_run(stepper_t *stepper);

float stepper_get_current_angle(stepper_t *stepper);
stepper_state_t stepper_get_state(stepper_t *stepper);
bool stepper_is_at_limit(stepper_t *stepper);
bool stepper_is_homed(stepper_t *stepper);

#endif