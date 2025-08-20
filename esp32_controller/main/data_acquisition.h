#ifndef DATA_ACQUISITION_H
#define DATA_ACQUISITION_H

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

// Pin definitions for HX711
#define HX711_DT_PIN    GPIO_NUM_26
#define HX711_SCK_PIN   GPIO_NUM_25

// Physical constants
#define GRAVITY         9.81f

void data_acquisition_task(void *pvParameters);

#endif