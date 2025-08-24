#include "shared_state.h"
#include "esp_log.h"
#include <string.h>

static const char *TAG = "SHARED_STATE";

// Global variables
system_state_t g_system_state;
SemaphoreHandle_t g_state_mutex = NULL;
QueueHandle_t g_motor_command_queue = NULL;
EventGroupHandle_t g_event_group = NULL;

esp_err_t shared_state_init(void) {
    // Initialize mutex
    g_state_mutex = xSemaphoreCreateMutex();
    if (g_state_mutex == NULL) {
        ESP_LOGE(TAG, "Failed to create state mutex");
        return ESP_FAIL;
    }
    
    // Initialize command queue
    g_motor_command_queue = xQueueCreate(10, sizeof(motor_command_t));
    if (g_motor_command_queue == NULL) {
        ESP_LOGE(TAG, "Failed to create motor command queue");
        return ESP_FAIL;
    }
    
    // Initialize event group
    g_event_group = xEventGroupCreate();
    if (g_event_group == NULL) {
        ESP_LOGE(TAG, "Failed to create event group");
        return ESP_FAIL;
    }
    
    // Initialize system state
    memset(&g_system_state, 0, sizeof(system_state_t));
    strcpy(g_system_state.gearbox_type, "B");
    g_system_state.arm_length_mm = 100;
    g_system_state.max_speed = 1000;
    g_system_state.max_acceleration = 500;
    
    ESP_LOGI(TAG, "Shared state initialized");
    return ESP_OK;
}

void update_motor_state(float angle, bool homed, bool moving) {
    if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(100)) == pdTRUE) {
        g_system_state.current_angle = angle;
        g_system_state.motor_homed = homed;
        g_system_state.motor_moving = moving;
        xSemaphoreGive(g_state_mutex);
    }
}

void update_load_cell_data(float weight, float force, float torque) {
    if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(100)) == pdTRUE) {
        g_system_state.current_weight = weight;
        g_system_state.current_force = force;
        g_system_state.current_torque = torque;
        xSemaphoreGive(g_state_mutex);
        
        // Signal that new data is ready
        xEventGroupSetBits(g_event_group, DATA_READY_BIT);
    }
}

void set_test_config(const char* gearbox, int arm_length, int speed, int acc) {
    if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(100)) == pdTRUE) {
        strncpy(g_system_state.gearbox_type, gearbox, sizeof(g_system_state.gearbox_type) - 1);
        g_system_state.arm_length_mm = arm_length;
        g_system_state.max_speed = speed;
        g_system_state.max_acceleration = acc;
        xSemaphoreGive(g_state_mutex);
        
        ESP_LOGI(TAG, "Test config updated: %s, %dmm, %d, %d", gearbox, arm_length, speed, acc);
    }
}

bool is_system_ready(void) {
    bool ready = false;
    if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(100)) == pdTRUE) {
        // System is ready for basic operations if subsystems are initialized
        ready = g_system_state.system_ready;
        xSemaphoreGive(g_state_mutex);
    }
    return ready;
}

bool is_system_ready_for_movement(void) {
    bool ready = false;
    if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(100)) == pdTRUE) {
        // Movement requires both system ready AND motor homed
        ready = g_system_state.system_ready && g_system_state.motor_homed;
        xSemaphoreGive(g_state_mutex);
    }
    return ready;
}

void set_error(const char* error_msg) {
    if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(100)) == pdTRUE) {
        strncpy(g_system_state.error_message, error_msg, sizeof(g_system_state.error_message) - 1);
        g_system_state.system_ready = false;
        xSemaphoreGive(g_state_mutex);
        
        ESP_LOGE(TAG, "System error: %s", error_msg);
    }
}

void clear_error(void) {
    if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(100)) == pdTRUE) {
        memset(g_system_state.error_message, 0, sizeof(g_system_state.error_message));
        g_system_state.system_ready = true;
        xSemaphoreGive(g_state_mutex);
        
        ESP_LOGI(TAG, "Error cleared");
    }
}