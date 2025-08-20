#ifndef STEPPER_H
#define STEPPER_H

#include "driver/gpio.h"
#include "esp_err.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

typedef enum {
    STEPPER_IDLE,
    STEPPER_MOVING,
    STEPPER_HOMING,
    STEPPER_ERROR
} stepper_state_t;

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
    
    TickType_t last_step_time;
    TickType_t step_interval;
} stepper_t;

esp_err_t stepper_init(stepper_t *stepper, gpio_num_t step_pin, gpio_num_t dir_pin, gpio_num_t limit_pin);
void stepper_set_steps_per_rev(stepper_t *stepper, float steps_per_rev);
void stepper_set_reduction(stepper_t *stepper, float reduction);
void stepper_set_max_speed(stepper_t *stepper, float max_speed);
void stepper_set_acceleration(stepper_t *stepper, float acceleration);

esp_err_t stepper_move_to_angle(stepper_t *stepper, float angle);
esp_err_t stepper_home(stepper_t *stepper);
void stepper_stop(stepper_t *stepper);
void stepper_run(stepper_t *stepper);

float stepper_get_current_angle(stepper_t *stepper);
stepper_state_t stepper_get_state(stepper_t *stepper);
bool stepper_is_at_limit(stepper_t *stepper);

#endif