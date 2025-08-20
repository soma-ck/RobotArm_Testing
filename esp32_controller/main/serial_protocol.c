#include "serial_protocol.h"
#include "shared_state.h"
#include "driver/uart.h"
#include "esp_log.h"
#include <string.h>
#include <stdio.h>
#include <time.h>

static const char *TAG = "SERIAL_PROTOCOL";

#define UART_NUM UART_NUM_0
#define BUF_SIZE 1024

esp_err_t serial_protocol_init(void) {
    uart_config_t uart_config = {
        .baud_rate = 115200,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };
    
    ESP_ERROR_CHECK(uart_driver_install(UART_NUM, BUF_SIZE * 2, 0, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(UART_NUM, &uart_config));
    ESP_ERROR_CHECK(uart_set_pin(UART_NUM, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE, 
                                 UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE));
    
    ESP_LOGI(TAG, "Serial protocol initialized");
    return ESP_OK;
}

void send_response(const char* response) {
    uart_write_bytes(UART_NUM, response, strlen(response));
    uart_write_bytes(UART_NUM, "\n", 1);
}

void send_data_line(void) {
    char buffer[RESP_BUFFER_SIZE];
    time_t now = time(NULL);
    struct tm timeinfo;
    localtime_r(&now, &timeinfo);
    
    char timestamp[32];
    strftime(timestamp, sizeof(timestamp), "%Y-%m-%d %H:%M:%S", &timeinfo);
    
    if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(10)) == pdTRUE) {
        snprintf(buffer, sizeof(buffer), 
                "%s:%.1f,%.1f,%.3f,%.3f,%.3f",
                RESP_DATA,
                g_system_state.current_angle,
                g_system_state.target_angle,
                g_system_state.current_weight,
                g_system_state.current_force,
                g_system_state.current_torque);
        xSemaphoreGive(g_state_mutex);
        
        send_response(buffer);
    }
}

void send_status(void) {
    char buffer[RESP_BUFFER_SIZE];
    
    if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(10)) == pdTRUE) {
        snprintf(buffer, sizeof(buffer),
                "%s:ANGLE:%.1f,HOMED:%s,MOVING:%s,READY:%s",
                RESP_STATUS,
                g_system_state.current_angle,
                g_system_state.motor_homed ? "YES" : "NO",
                g_system_state.motor_moving ? "YES" : "NO",
                g_system_state.system_ready ? "YES" : "NO");
        xSemaphoreGive(g_state_mutex);
        
        send_response(buffer);
    }
}

static void process_command(const char* cmd) {
    char command[CMD_BUFFER_SIZE];
    strncpy(command, cmd, sizeof(command) - 1);
    command[sizeof(command) - 1] = '\0';
    
    // Remove newline characters
    char* newline = strchr(command, '\n');
    if (newline) *newline = '\0';
    newline = strchr(command, '\r');
    if (newline) *newline = '\0';
    
    ESP_LOGI(TAG, "Received command: %s", command);
    
    if (strncmp(command, "INIT:", 5) == 0) {
        // INIT:B,100,1000,500
        char gearbox[8];
        int arm_length, speed, acc;
        
        if (sscanf(command + 5, "%7[^,],%d,%d,%d", gearbox, &arm_length, &speed, &acc) == 4) {
            set_test_config(gearbox, arm_length, speed, acc);
            send_response("OK:INITIALIZED");
        } else {
            send_response("ERROR:INVALID_INIT_FORMAT");
        }
    }
    else if (strcmp(command, "HOME") == 0) {
        motor_command_t cmd = {.type = CMD_HOME, .value = 0};
        if (xQueueSend(g_motor_command_queue, &cmd, pdMS_TO_TICKS(100)) == pdTRUE) {
            send_response("OK:HOMING");
        } else {
            send_response("ERROR:QUEUE_FULL");
        }
    }
    else if (strncmp(command, "MOVE:", 5) == 0) {
        float angle;
        if (sscanf(command + 5, "%f", &angle) == 1) {
            motor_command_t cmd = {.type = CMD_MOVE_TO_ANGLE, .value = angle};
            if (xQueueSend(g_motor_command_queue, &cmd, pdMS_TO_TICKS(100)) == pdTRUE) {
                send_response("OK:MOVING");
            } else {
                send_response("ERROR:QUEUE_FULL");
            }
        } else {
            send_response("ERROR:INVALID_ANGLE");
        }
    }
    else if (strcmp(command, "STOP") == 0) {
        motor_command_t cmd = {.type = CMD_STOP, .value = 0};
        xQueueSend(g_motor_command_queue, &cmd, 0);
        xEventGroupSetBits(g_event_group, EMERGENCY_STOP_BIT);
        send_response("OK:STOPPED");
    }
    else if (strcmp(command, "STATUS") == 0) {
        send_status();
    }
    else if (strcmp(command, "START_LOG") == 0) {
        if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(100)) == pdTRUE) {
            g_system_state.logging_enabled = true;
            xSemaphoreGive(g_state_mutex);
        }
        send_response("OK:LOGGING_STARTED");
    }
    else if (strcmp(command, "STOP_LOG") == 0) {
        if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(100)) == pdTRUE) {
            g_system_state.logging_enabled = false;
            xSemaphoreGive(g_state_mutex);
        }
        send_response("OK:LOGGING_STOPPED");
    }
    else if (strcmp(command, "READY") == 0) {
        if (is_system_ready()) {
            send_response("OK:READY");
        } else {
            send_response("ERROR:NOT_READY");
        }
    }
    else {
        send_response("ERROR:UNKNOWN_COMMAND");
    }
}

void serial_protocol_task(void *pvParameters) {
    uint8_t data[BUF_SIZE];
    char cmd_buffer[CMD_BUFFER_SIZE];
    int cmd_pos = 0;
    
    ESP_LOGI(TAG, "Serial protocol task started");
    
    while (1) {
        int len = uart_read_bytes(UART_NUM, data, BUF_SIZE - 1, pdMS_TO_TICKS(20));
        
        if (len > 0) {
            data[len] = '\0';
            
            for (int i = 0; i < len; i++) {
                if (data[i] == '\n' || data[i] == '\r') {
                    if (cmd_pos > 0) {
                        cmd_buffer[cmd_pos] = '\0';
                        process_command(cmd_buffer);
                        cmd_pos = 0;
                    }
                } else if (cmd_pos < CMD_BUFFER_SIZE - 1) {
                    cmd_buffer[cmd_pos++] = data[i];
                }
            }
        }
        
        // Send periodic data if logging is enabled
        bool logging_enabled = false;
        if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(10)) == pdTRUE) {
            logging_enabled = g_system_state.logging_enabled;
            xSemaphoreGive(g_state_mutex);
        }
        
        if (logging_enabled) {
            // Wait for new data
            EventBits_t bits = xEventGroupWaitBits(g_event_group, DATA_READY_BIT, 
                                                  pdTRUE, pdFALSE, pdMS_TO_TICKS(50));
            if (bits & DATA_READY_BIT) {
                send_data_line();
            }
        }
        
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}