#ifndef DATA_ACQUISITION_H
#define DATA_ACQUISITION_H

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_err.h"
#include <stddef.h>
#include <stdint.h>

// Pin definitions for HX711
#define HX711_DT_PIN    GPIO_NUM_26
#define HX711_SCK_PIN   GPIO_NUM_25

// Physical constants
#define GRAVITY         9.81f

void data_acquisition_task(void *pvParameters);

// HX711 control helpers (thread-safe)
esp_err_t daq_load_cell_tare(uint8_t times);
esp_err_t daq_load_cell_set_scale(float scale);
esp_err_t daq_load_cell_set_offset(long offset);
esp_err_t daq_load_cell_set_gain(uint8_t gain_pulses);

// HX711 getters (thread-safe)
esp_err_t daq_load_cell_get_raw_average(uint8_t times, long *out_raw);
esp_err_t daq_load_cell_get_units(uint8_t times, float *out_units);
esp_err_t daq_load_cell_get_status(char *buf, size_t len);
esp_err_t daq_load_cell_get_params(long *offset, float *scale, uint8_t *gain_pulses);

#endif