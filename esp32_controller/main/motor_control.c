#include "motor_control.h"
#include "shared_state.h"
#include "stepper.h"
#include "esp_log.h"

static const char *TAG = "MOTOR_CTRL";

void motor_control_task(void *pvParameters) {
    ESP_LOGI(TAG, "Motor control task started on Core %d", xPortGetCoreID());
    
    // Initialize stepper motor
    stepper_t stepper;
    ESP_ERROR_CHECK(stepper_init(&stepper, MOTOR_STEP_PIN, MOTOR_DIR_PIN, MOTOR_LIMIT_PIN));
    
    // Set default parameters
    stepper_set_steps_per_rev(&stepper, 800.0);
    stepper_set_reduction(&stepper, 18.0);
    stepper_set_max_speed(&stepper, 1000.0);
    stepper_set_acceleration(&stepper, 500.0);
    
    motor_command_t cmd;
    TickType_t last_update = xTaskGetTickCount();
    
    ESP_LOGI(TAG, "Motor initialized, waiting for commands...");
    
    while (1) {
        // Check for emergency stop (non-blocking)
        EventBits_t bits = xEventGroupGetBits(g_event_group);
        if (bits & EMERGENCY_STOP_BIT) {
            stepper_stop(&stepper);
            xEventGroupClearBits(g_event_group, EMERGENCY_STOP_BIT);
            ESP_LOGW(TAG, "Emergency stop activated");
        }
        
        // Process commands from queue (non-blocking)
        if (xQueueReceive(g_motor_command_queue, &cmd, 0) == pdTRUE) {
            ESP_LOGI(TAG, "Processing command type: %d, value: %.1f", cmd.type, cmd.value);
            
            switch (cmd.type) {
                case CMD_HOME:
                    if (stepper_home(&stepper) == ESP_OK) {
                        ESP_LOGI(TAG, "Homing started");
                    }
                    break;
                    
                case CMD_MOVE_TO_ANGLE:
                    if (!stepper_is_homed(&stepper)) {
                        ESP_LOGW(TAG, "Cannot move to angle - motor not homed. Please HOME first.");
                        set_error("Motor not homed - HOME required");
                        break;
                    }
                    if (stepper_move_to_angle(&stepper, cmd.value) == ESP_OK) {
                        if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(10)) == pdTRUE) {
                            g_system_state.target_angle = cmd.value;
                            xSemaphoreGive(g_state_mutex);
                        }
                        ESP_LOGI(TAG, "Moving to angle %.1f°", cmd.value);
                    }
                    break;
                    
                case CMD_STOP:
                    stepper_stop(&stepper);
                    ESP_LOGI(TAG, "Motor stopped");
                    break;
                    
                case CMD_SET_SPEED:
                    stepper_set_max_speed(&stepper, cmd.value);
                    ESP_LOGI(TAG, "Max speed set to %.1f", cmd.value);
                    break;
                    
                case CMD_SET_ACCELERATION:
                    stepper_set_acceleration(&stepper, cmd.value);
                    ESP_LOGI(TAG, "Acceleration set to %.1f", cmd.value);
                    break;
                    
                default:
                    ESP_LOGW(TAG, "Unknown command type: %d", cmd.type);
                    break;
            }
        }
        
        // Run the stepper motor (this handles the actual stepping)
        stepper_run(&stepper);
        
        // Update shared state every 50ms to avoid overwhelming the system
        TickType_t current_time = xTaskGetTickCount();
        if (current_time - last_update >= pdMS_TO_TICKS(50)) {
            stepper_state_t state = stepper_get_state(&stepper);
            float current_angle = stepper_get_current_angle(&stepper);
            bool is_homed = stepper_is_homed(&stepper);
            bool is_moving = (state == STEPPER_MOVING || state == STEPPER_HOMING);
            
            // Update shared state
            update_motor_state(current_angle, is_homed, is_moving);
            
            // Signal events
            static bool was_homed = false;  // Track previous homed state
            if (is_homed && !was_homed) {
                // Just completed homing - clear any previous errors
                clear_error();
                xEventGroupSetBits(g_event_group, MOTOR_HOMED_BIT);
                ESP_LOGI(TAG, "Homing completed");
                was_homed = true;
            }
            
            static bool was_moving = false;  // Track previous moving state
            if (!is_moving && was_moving && state == STEPPER_IDLE) {
                // Just completed a move
                xEventGroupSetBits(g_event_group, MOTOR_MOVE_COMPLETE_BIT);
                ESP_LOGI(TAG, "Move completed to %.1f°", current_angle);
            }
            was_moving = is_moving;
            
            last_update = current_time;
        }
        
        // Motor control loop at 100Hz (sufficient for smooth control)
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}