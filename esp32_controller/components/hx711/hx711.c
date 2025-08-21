#include "hx711.h"
#include "esp_rom_sys.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_log.h"

static const char *TAG = "HX711";

esp_err_t hx711_init(hx711_t *hx711, gpio_num_t dout_pin, gpio_num_t sck_pin) {
    hx711->dout_pin = dout_pin;
    hx711->sck_pin = sck_pin;
    hx711->scale_factor = 1.0;
    hx711->offset = 0;
    
    gpio_config_t io_conf = {};
    
    // Configure DOUT pin as input with pull-down (required for many HX711 boards)
    io_conf.intr_type = GPIO_INTR_DISABLE;
    io_conf.mode = GPIO_MODE_INPUT;
    io_conf.pin_bit_mask = (1ULL << dout_pin);
    io_conf.pull_down_en = 1;  // Enable pull-down resistor
    io_conf.pull_up_en = 0;
    gpio_config(&io_conf);
    
    // Configure SCK pin as output
    io_conf.mode = GPIO_MODE_OUTPUT;
    io_conf.pin_bit_mask = (1ULL << sck_pin);
    gpio_config(&io_conf);
    
    // Ensure SCK is LOW to wake up HX711 and start normal operation
    gpio_set_level(sck_pin, 0);
    
    // Wait for HX711 to wake up and start first conversion
    vTaskDelay(pdMS_TO_TICKS(100));  // 100ms startup delay
    
    // Check if HX711 is responding
    int ready_count = 0;
    for (int i = 0; i < 50; i++) {  // Check for 500ms
        if (gpio_get_level(dout_pin) == 0) {
            ready_count++;
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
    
    ESP_LOGI(TAG, "HX711 initialized on pins DOUT:%d SCK:%d", dout_pin, sck_pin);
    ESP_LOGI(TAG, "HX711 ready signals detected: %d/50 (should be >0)", ready_count);
    
    if (ready_count == 0) {
        ESP_LOGW(TAG, "HX711 never showed ready state - check connections!");
    }
    
    return ESP_OK;
}

bool hx711_is_ready(hx711_t *hx711) {
    return gpio_get_level(hx711->dout_pin) == 0;
}

long hx711_read(hx711_t *hx711) {
    long value = 0;
    
    // Wait for the chip to become ready
    while (!hx711_is_ready(hx711)) {
        vTaskDelay(1);
    }
    
    // Read 24 bits
    for (int i = 0; i < 24; i++) {
        gpio_set_level(hx711->sck_pin, 1);
        esp_rom_delay_us(1);
        value = (value << 1) | gpio_get_level(hx711->dout_pin);
        gpio_set_level(hx711->sck_pin, 0);
        esp_rom_delay_us(1);
    }
    
    // Set gain for next reading (1 additional pulse for gain 128)
    gpio_set_level(hx711->sck_pin, 1);
    esp_rom_delay_us(1);
    gpio_set_level(hx711->sck_pin, 0);
    esp_rom_delay_us(1);
    
    // Convert to signed 24-bit value
    if (value & 0x800000) {
        value |= 0xFF000000;
    }
    
    return value;
}

long hx711_read_average(hx711_t *hx711, uint8_t times) {
    long sum = 0;
    for (uint8_t i = 0; i < times; i++) {
        sum += hx711_read(hx711);
    }
    return sum / times;
}

float hx711_get_units(hx711_t *hx711, uint8_t times) {
    return (float)(hx711_read_average(hx711, times) - hx711->offset) / hx711->scale_factor;
}

esp_err_t hx711_tare(hx711_t *hx711, uint8_t times) {
    long sum = hx711_read_average(hx711, times);
    hx711->offset = sum;
    ESP_LOGI(TAG, "Tare completed, offset: %ld", hx711->offset);
    return ESP_OK;
}

void hx711_set_scale(hx711_t *hx711, float scale) {
    hx711->scale_factor = scale;
    ESP_LOGI(TAG, "Scale factor set to: %.2f", scale);
}

void hx711_set_offset(hx711_t *hx711, long offset) {
    hx711->offset = offset;
}

void hx711_power_down(hx711_t *hx711) {
    gpio_set_level(hx711->sck_pin, 1);
}

void hx711_power_up(hx711_t *hx711) {
    gpio_set_level(hx711->sck_pin, 0);
}