#include "hx711.h"
#include "esp_rom_sys.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/portmacro.h"
#include "esp_log.h"
#include <string.h>

static const char *TAG = "HX711";

// Critical section to ensure SCK high time never exceeds 60us due to preemption
static portMUX_TYPE hx711_mux = portMUX_INITIALIZER_UNLOCKED;

// Internal helpers
static inline void hx711_pulse_sck(gpio_num_t sck) {
    gpio_set_level(sck, 1);
    // Datasheet t1/t2 min 0.2us. Use 2us for safety.
    esp_rom_delay_us(2);
    gpio_set_level(sck, 0);
    esp_rom_delay_us(2);
}

static int32_t hx711_read_raw_blocking(hx711_t *hx711, TickType_t timeoutTicks) {
    // Wait ready with timeout
    TickType_t start = xTaskGetTickCount();
    while (gpio_get_level(hx711->dout_pin) != 0) {
        if ((xTaskGetTickCount() - start) > timeoutTicks) {
            ESP_LOGW(TAG, "Timeout waiting for HX711 ready");
            return INT32_MIN; // signal error
        }
        vTaskDelay(pdMS_TO_TICKS(1));
    }

    int32_t value = 0;

    // Disable preemption during bit clocking to avoid >60us SCK high (would power down HX711)
    portENTER_CRITICAL(&hx711_mux);
    // Read 24 bits, MSB first
    for (int i = 0; i < 24; i++) {
        gpio_set_level(hx711->sck_pin, 1);
        // Keep >1us high, <<60us to avoid power down
        esp_rom_delay_us(2);
        value = (value << 1) | gpio_get_level(hx711->dout_pin);
        gpio_set_level(hx711->sck_pin, 0);
        esp_rom_delay_us(2);
    }

    // Sign extend 24-bit two's complement
    if (value & 0x800000) {
        value |= 0xFF000000;
    }

    // Apply gain pulses for NEXT conversion
    uint8_t pulses = hx711->gain_pulses ? hx711->gain_pulses : 1; // default A,128
    for (uint8_t i = 0; i < pulses; i++) {
        // These are short pulses inside the same critical section
        hx711_pulse_sck(hx711->sck_pin);
    }
    portEXIT_CRITICAL(&hx711_mux);

    return value;
}

// Simple median of up to 7 samples (odd N) for noise rejection
static int32_t median3(int32_t a, int32_t b, int32_t c) {
    if (a > b) { int32_t t=a; a=b; b=t; }
    if (b > c) { int32_t t=b; b=c; c=t; }
    if (a > b) { int32_t t=a; a=b; b=t; }
    return b;
}

esp_err_t hx711_init(hx711_t *hx711, gpio_num_t dout_pin, gpio_num_t sck_pin) {
    memset(hx711, 0, sizeof(*hx711));
    hx711->dout_pin = dout_pin;
    hx711->sck_pin = sck_pin;
    hx711->scale_factor = 1.0f;
    hx711->offset = 0;
    hx711->gain_pulses = 1; // Channel A, Gain 128 by default

    gpio_config_t io_conf = {};

    // Configure DOUT pin as input. Do NOT enable pull-ups/downs by default; many HX711 boards already have a pull-up, and enabling
    // pull-down can fight the board, increasing noise. Let the external circuit define it.
    io_conf.intr_type = GPIO_INTR_DISABLE;
    io_conf.mode = GPIO_MODE_INPUT;
    io_conf.pin_bit_mask = (1ULL << dout_pin);
    io_conf.pull_down_en = 0;
    io_conf.pull_up_en = 0;
    gpio_config(&io_conf);

    // Configure SCK pin as output and keep LOW
    io_conf.mode = GPIO_MODE_OUTPUT;
    io_conf.pin_bit_mask = (1ULL << sck_pin);
    io_conf.pull_down_en = 0;
    io_conf.pull_up_en = 0;
    gpio_config(&io_conf);
    gpio_set_level(sck_pin, 0);

    // Startup wait: ensure ADC is awake and performing conversions
    vTaskDelay(pdMS_TO_TICKS(100));

    // Discard a few initial readings to settle
    for (int i = 0; i < 3; i++) {
        (void)hx711_read_raw_blocking(hx711, pdMS_TO_TICKS(200));
    }

    ESP_LOGI(TAG, "HX711 initialized on pins DOUT:%d SCK:%d (gain pulses=%u)", dout_pin, sck_pin, hx711->gain_pulses);
    return ESP_OK;
}

bool hx711_is_ready(hx711_t *hx711) {
    return gpio_get_level(hx711->dout_pin) == 0;
}

long hx711_read(hx711_t *hx711) {
    int32_t v = hx711_read_raw_blocking(hx711, pdMS_TO_TICKS(250));
    if (v == INT32_MIN) {
        return 0; // on timeout return 0 to avoid NANs upstream
    }
    return v;
}

long hx711_read_average(hx711_t *hx711, uint8_t times) {
    if (times <= 1) {
        return hx711_read(hx711);
    }

    // Use median-of-3 on small counts, or simple average on larger counts
    if (times == 3) {
        int32_t a = hx711_read(hx711);
        int32_t b = hx711_read(hx711);
        int32_t c = hx711_read(hx711);
        return median3(a, b, c);
    }

    int64_t sum = 0;
    for (uint8_t i = 0; i < times; i++) {
        sum += hx711_read(hx711);
    }
    return (long)(sum / times);
}

float hx711_get_units(hx711_t *hx711, uint8_t times) {
    // Many setups exhibit 24-bit LSB jitter. Apply small deadband around offset before scaling.
    const int32_t raw = hx711_read_average(hx711, times);
    const int32_t delta = raw - hx711->offset;

    // Deadband of +/- 10 raw counts to reduce idle flicker (tune as needed)
    int32_t filtered = delta;
    if (delta > -10 && delta < 10) {
        filtered = 0;
    }

    return (float)filtered / (hx711->scale_factor != 0.0f ? hx711->scale_factor : 1.0f);
}

esp_err_t hx711_tare(hx711_t *hx711, uint8_t times) {
    // Use median of several averages to avoid drift from outliers
    if (times < 3) times = 3;
    int32_t a = hx711_read_average(hx711, times);
    int32_t b = hx711_read_average(hx711, times);
    int32_t c = hx711_read_average(hx711, times);
    int32_t off = median3(a, b, c);
    hx711->offset = off;
    ESP_LOGI(TAG, "Tare completed, offset: %ld (a=%ld b=%ld c=%ld)", hx711->offset, (long)a, (long)b, (long)c);
    return ESP_OK;
}

void hx711_set_scale(hx711_t *hx711, float scale) {
    hx711->scale_factor = scale;
    ESP_LOGI(TAG, "Scale factor set to: %.5f", scale);
}

void hx711_set_offset(hx711_t *hx711, long offset) {
    hx711->offset = offset;
}

void hx711_power_down(hx711_t *hx711) {
    gpio_set_level(hx711->sck_pin, 1);
    // t6 >= 60us to enter power down; keep longer
    esp_rom_delay_us(80);
}

void hx711_power_up(hx711_t *hx711) {
    gpio_set_level(hx711->sck_pin, 0);
    // t7 >= 60us before start of data retrieval; wait a bit
    esp_rom_delay_us(80);
}

void hx711_set_gain(hx711_t *hx711, uint8_t gain_pulses) {
    if (gain_pulses == 1 || gain_pulses == 2 || gain_pulses == 3) {
        hx711->gain_pulses = gain_pulses;
        ESP_LOGI(TAG, "HX711 gain set: pulses=%u (1=A128, 3=A64, 2=B32)", gain_pulses);
    } else {
        ESP_LOGW(TAG, "Invalid gain pulses=%u; keeping %u", gain_pulses, hx711->gain_pulses);
    }
}