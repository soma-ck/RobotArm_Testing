#ifndef HX711_H
#define HX711_H

#include "driver/gpio.h"
#include "esp_err.h"

typedef struct {
    gpio_num_t dout_pin;
    gpio_num_t sck_pin;
    float scale_factor;
    long offset;
} hx711_t;

esp_err_t hx711_init(hx711_t *hx711, gpio_num_t dout_pin, gpio_num_t sck_pin);
esp_err_t hx711_tare(hx711_t *hx711, uint8_t times);
long hx711_read(hx711_t *hx711);
long hx711_read_average(hx711_t *hx711, uint8_t times);
float hx711_get_units(hx711_t *hx711, uint8_t times);
void hx711_set_scale(hx711_t *hx711, float scale);
void hx711_set_offset(hx711_t *hx711, long offset);
bool hx711_is_ready(hx711_t *hx711);
void hx711_power_down(hx711_t *hx711);
void hx711_power_up(hx711_t *hx711);

#endif