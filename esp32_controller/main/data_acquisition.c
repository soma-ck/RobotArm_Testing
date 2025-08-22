#include "data_acquisition.h"
#include "shared_state.h"
#include "hx711.h"
#include "esp_log.h"
#include <math.h>
#include "freertos/semphr.h"
#include <stdio.h>

static const char *TAG = "DATA_ACQ";

// Module-local HX711 instance and mutex for thread-safe access
static hx711_t s_load_cell;
static SemaphoreHandle_t s_hx711_mutex = NULL;
static bool s_hx711_inited = false;

void data_acquisition_task(void *pvParameters) {
    ESP_LOGI(TAG, "Data acquisition task started on Core %d", xPortGetCoreID());
    
    // Create mutex for HX711 access
    if (!s_hx711_mutex) {
        s_hx711_mutex = xSemaphoreCreateMutex();
    }
    
    // Initialize HX711 load cell
    if (s_hx711_mutex) xSemaphoreTake(s_hx711_mutex, portMAX_DELAY);
    ESP_ERROR_CHECK(hx711_init(&s_load_cell, HX711_DT_PIN, HX711_SCK_PIN));
    // Explicitly select Channel A, Gain 128 (1 pulse)
    hx711_set_gain(&s_load_cell, 1);
    
    // Set calibration factor (from original code)
    hx711_set_scale(&s_load_cell, 106.0);
    if (s_hx711_mutex) xSemaphoreGive(s_hx711_mutex);
    
    // Wait for system to stabilize
    vTaskDelay(pdMS_TO_TICKS(2000));
    
    // Perform initial tare
    ESP_LOGI(TAG, "Performing initial tare...");
    if (s_hx711_mutex) xSemaphoreTake(s_hx711_mutex, portMAX_DELAY);
    hx711_tare(&s_load_cell, 10);
    s_hx711_inited = true;
    if (s_hx711_mutex) xSemaphoreGive(s_hx711_mutex);
    
    ESP_LOGI(TAG, "Load cell initialized and tared");
    
    // Mark load cell as ready in system state
    if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(100)) == pdTRUE) {
        g_system_state.system_ready = true;
        xSemaphoreGive(g_state_mutex);
    }
    
    TickType_t last_reading = xTaskGetTickCount();
    
    // Simple EMA smoothing for weight
    bool ema_initialized = false;
    float weight_ema = 0.0f;
    const float alpha = 0.25f; // smoothing factor (0..1], higher = less smoothing

    while (1) {
        // Read load cell at 5Hz (200ms interval)
        TickType_t current_time = xTaskGetTickCount();
        if (current_time - last_reading >= pdMS_TO_TICKS(200)) {
            
            // Check if HX711 is ready
            bool ready = false;
            if (s_hx711_mutex) xSemaphoreTake(s_hx711_mutex, portMAX_DELAY);
            ready = hx711_is_ready(&s_load_cell);
            if (ready) {
                // Get weight reading using median-of-3 samples for stability
                // Match Arduino scaling: (-1) * (scale.get_units(5) / 1000.0)
                float weight_kg_instant = (-1.0f) * (hx711_get_units(&s_load_cell, 3) / 1000.0f);
                if (s_hx711_mutex) xSemaphoreGive(s_hx711_mutex);

                // Apply EMA smoothing
                if (!ema_initialized) {
                    weight_ema = weight_kg_instant;
                    ema_initialized = true;
                } else {
                    weight_ema = alpha * weight_kg_instant + (1.0f - alpha) * weight_ema;
                }
                float weight_kg = weight_ema;
                
                // Calculate force in Newtons
                float force_n = weight_kg * GRAVITY;
                
                // Calculate torque directly from measured force and arm length
                // Load cell measures actual perpendicular force, no angle dependency needed
                float arm_length_m = 0.1f;   // Default 10cm
                if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(10)) == pdTRUE) {
                    arm_length_m = g_system_state.arm_length_mm / 1000.0f;
                    xSemaphoreGive(g_state_mutex);
                }

                // Direct torque calculation: T = F × r (no angle component)
                float torque_nm = force_n * arm_length_m;
                
                // Small-value cleanup to reduce jitter around zero
                if (fabsf(torque_nm) < 1e-4f) {
                    torque_nm = 0.0f;
                }
                
                // Update shared state
                update_load_cell_data(weight_kg, force_n, torque_nm);
                
                // Logging disabled to prevent flooding
            } else {
                if (s_hx711_mutex) xSemaphoreGive(s_hx711_mutex);
                static int not_ready_count = 0;
                static int debug_counter = 0;
                not_ready_count++;
                
                // Log detailed debug info occasionally
                if (++debug_counter >= 500) {
                    int dout_level = gpio_get_level(HX711_DT_PIN);
                    int sck_level = gpio_get_level(HX711_SCK_PIN);
                    ESP_LOGW(TAG, "HX711 not ready - DOUT:%d SCK:%d (not_ready_count:%d)", 
                            dout_level, sck_level, not_ready_count);
                    ESP_LOGW(TAG, "Check: 1)Load cell connected 2)Power supply 3)Wiring DT=26,SCK=25");
                    debug_counter = 0;
                }
            }
            
            last_reading = current_time;
        }
        
        // Short delay to prevent task starvation
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}

// ========= Public helper APIs for load cell control =========
esp_err_t daq_load_cell_tare(uint8_t times) {
    if (!s_hx711_inited || !s_hx711_mutex) return ESP_ERR_INVALID_STATE;
    if (xSemaphoreTake(s_hx711_mutex, pdMS_TO_TICKS(500)) != pdTRUE) return ESP_ERR_TIMEOUT;
    esp_err_t res = hx711_tare(&s_load_cell, times);
    xSemaphoreGive(s_hx711_mutex);
    return res;
}

esp_err_t daq_load_cell_set_scale(float scale) {
    if (!s_hx711_inited || !s_hx711_mutex) return ESP_ERR_INVALID_STATE;
    if (xSemaphoreTake(s_hx711_mutex, pdMS_TO_TICKS(200)) != pdTRUE) return ESP_ERR_TIMEOUT;
    hx711_set_scale(&s_load_cell, scale);
    xSemaphoreGive(s_hx711_mutex);
    return ESP_OK;
}

esp_err_t daq_load_cell_set_offset(long offset) {
    if (!s_hx711_inited || !s_hx711_mutex) return ESP_ERR_INVALID_STATE;
    if (xSemaphoreTake(s_hx711_mutex, pdMS_TO_TICKS(200)) != pdTRUE) return ESP_ERR_TIMEOUT;
    hx711_set_offset(&s_load_cell, offset);
    xSemaphoreGive(s_hx711_mutex);
    return ESP_OK;
}

esp_err_t daq_load_cell_set_gain(uint8_t gain_pulses) {
    if (!s_hx711_inited || !s_hx711_mutex) return ESP_ERR_INVALID_STATE;
    if (xSemaphoreTake(s_hx711_mutex, pdMS_TO_TICKS(200)) != pdTRUE) return ESP_ERR_TIMEOUT;
    hx711_set_gain(&s_load_cell, gain_pulses);
    xSemaphoreGive(s_hx711_mutex);
    return ESP_OK;
}

esp_err_t daq_load_cell_get_raw_average(uint8_t times, long *out_raw) {
    if (!out_raw) return ESP_ERR_INVALID_ARG;
    if (!s_hx711_inited || !s_hx711_mutex) return ESP_ERR_INVALID_STATE;
    if (xSemaphoreTake(s_hx711_mutex, pdMS_TO_TICKS(500)) != pdTRUE) return ESP_ERR_TIMEOUT;
    long raw = hx711_read_average(&s_load_cell, times);
    xSemaphoreGive(s_hx711_mutex);
    *out_raw = raw;
    return ESP_OK;
}

esp_err_t daq_load_cell_get_units(uint8_t times, float *out_units) {
    if (!out_units) return ESP_ERR_INVALID_ARG;
    if (!s_hx711_inited || !s_hx711_mutex) return ESP_ERR_INVALID_STATE;
    if (xSemaphoreTake(s_hx711_mutex, pdMS_TO_TICKS(500)) != pdTRUE) return ESP_ERR_TIMEOUT;
    float u = hx711_get_units(&s_load_cell, times);
    xSemaphoreGive(s_hx711_mutex);
    *out_units = u;
    return ESP_OK;
}

esp_err_t daq_load_cell_get_status(char *buf, size_t len) {
    if (!buf || len == 0) return ESP_ERR_INVALID_ARG;
    bool ready = false;
    if (s_hx711_mutex) {
        if (xSemaphoreTake(s_hx711_mutex, pdMS_TO_TICKS(50)) == pdTRUE) {
            ready = hx711_is_ready(&s_load_cell);
            xSemaphoreGive(s_hx711_mutex);
        }
    }
    snprintf(buf, len, "READY:%s,DOUT:%d,SCK:%d", ready ? "YES" : "NO",
             gpio_get_level(HX711_DT_PIN), gpio_get_level(HX711_SCK_PIN));
    return ESP_OK;
}

esp_err_t daq_load_cell_get_params(long *offset, float *scale, uint8_t *gain_pulses) {
    if (!s_hx711_inited) return ESP_ERR_INVALID_STATE;
    if (offset) *offset = s_load_cell.offset;
    if (scale) *scale = s_load_cell.scale_factor;
    if (gain_pulses) *gain_pulses = s_load_cell.gain_pulses;
    return ESP_OK;
}