#ifndef MOTOR_CONTROL_H
#define MOTOR_CONTROL_H

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

// Pin definitions
#define MOTOR_STEP_PIN      GPIO_NUM_14
#define MOTOR_DIR_PIN       GPIO_NUM_12
#define MOTOR_LIMIT_PIN     GPIO_NUM_27

#ifdef __cplusplus
extern "C" {
#endif

void motor_control_task(void *pvParameters);

#ifdef __cplusplus
}
#endif

#endif