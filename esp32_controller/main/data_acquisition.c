#include "data_acquisition.h"
#include "shared_state.h"
#include "hx711.h"
#include "esp_log.h"

static const char *TAG = "DATA_ACQ";

void data_acquisition_task(void *pvParameters) {
    ESP_LOGI(TAG, "Data acquisition task started on Core %d", xPortGetCoreID());
    
    // Initialize HX711 load cell
    hx711_t load_cell;
    ESP_ERROR_CHECK(hx711_init(&load_cell, HX711_DT_PIN, HX711_SCK_PIN));
    
    // Set calibration factor (from original code)
    hx711_set_scale(&load_cell, 106.0);
    
    // Wait for system to stabilize
    vTaskDelay(pdMS_TO_TICKS(2000));
    
    // Perform initial tare
    ESP_LOGI(TAG, "Performing initial tare...");
    hx711_tare(&load_cell, 10);
    
    ESP_LOGI(TAG, "Load cell initialized and tared");
    
    TickType_t last_reading = xTaskGetTickCount();
    
    while (1) {
        // Read load cell at 5Hz (200ms interval)
        TickType_t current_time = xTaskGetTickCount();
        if (current_time - last_reading >= pdMS_TO_TICKS(200)) {
            
            // Check if HX711 is ready
            if (hx711_is_ready(&load_cell)) {
                // Get weight reading (average of 5 samples)
                float weight_kg = (-1.0) * (hx711_get_units(&load_cell, 5) / 1000.0);
                
                // Calculate force in Newtons
                float force_n = weight_kg * GRAVITY;
                
                // Calculate torque (need arm length from system state)
                float arm_length_m = 0.1;  // Default 10cm
                if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(10)) == pdTRUE) {
                    arm_length_m = g_system_state.arm_length_mm / 1000.0;
                    xSemaphoreGive(g_state_mutex);
                }
                
                float torque_nm = force_n * arm_length_m;
                
                // Update shared state
                update_load_cell_data(weight_kg, force_n, torque_nm);
                
                // Log data occasionally for debugging
                static int log_counter = 0;
                if (++log_counter >= 25) {  // Every 5 seconds (25 * 200ms)
                    ESP_LOGI(TAG, "Weight: %.3f kg, Force: %.3f N, Torque: %.3f Nm", 
                            weight_kg, force_n, torque_nm);
                    log_counter = 0;
                }
                
            } else {
                ESP_LOGW(TAG, "HX711 not ready");
            }
            
            last_reading = current_time;
        }
        
        // Check for system errors or calibration requests
        // This could be extended to handle tare commands from serial interface
        
        // Short delay to prevent task starvation
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}