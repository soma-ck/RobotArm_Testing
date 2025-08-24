#include "serial_protocol.h"
#include "shared_state.h"
#include "driver/uart.h"
#include "esp_log.h"
#include <string.h>
#include <stdio.h>
#include <time.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "data_acquisition.h"

static const char *TAG = "SERIAL_PROTOCOL";

#define UART_NUM UART_NUM_0
#define BUF_SIZE 1024

// Protocol v2 globals - separate queues by priority
static QueueHandle_t g_priority_queues[4] = {NULL}; // Critical, High, Normal, Low
QueueHandle_t g_message_queue = NULL; // Kept for backward compatibility, maps to normal priority
static uint32_t g_sequence_counter = 1;
static SemaphoreHandle_t g_sequence_mutex = NULL;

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
    
    // Initialize protocol v2 components - create priority queues
    for (int i = 0; i < 4; i++) {
        g_priority_queues[i] = xQueueCreate(MSG_QUEUE_SIZE, sizeof(protocol_message_t));
        if (!g_priority_queues[i]) {
            ESP_LOGE(TAG, "Failed to create priority queue %d", i);
            return ESP_FAIL;
        }
    }
    
    // Set backward compatibility queue to normal priority
    g_message_queue = g_priority_queues[MSG_PRIORITY_NORMAL];
    
    g_sequence_mutex = xSemaphoreCreateMutex();
    
    if (!g_sequence_mutex) {
        ESP_LOGE(TAG, "Failed to create protocol v2 components");
        return ESP_FAIL;
    }
    
    // Note: Using printf for output instead of direct UART to avoid UART0 conflicts
    ESP_LOGI(TAG, "Using printf() for responses to avoid UART0 conflicts");
    
    ESP_LOGI(TAG, "Serial protocol v%d initialized", PROTOCOL_VERSION);
    return ESP_OK;
}

// Protocol v2 implementation
uint32_t get_next_sequence_id(void) {
    uint32_t seq_id = 0;
    if (xSemaphoreTake(g_sequence_mutex, pdMS_TO_TICKS(100)) == pdTRUE) {
        seq_id = g_sequence_counter++;
        if (g_sequence_counter > MAX_SEQUENCE_ID) {
            g_sequence_counter = 1;
        }
        xSemaphoreGive(g_sequence_mutex);
    }
    return seq_id;
}

esp_err_t send_prioritized_message(message_type_t type, message_priority_t priority, 
                                  const char* payload, uint32_t sequence_id) {
    if (!payload || priority < 0 || priority >= 4 || !g_priority_queues[priority]) {
        return ESP_ERR_INVALID_ARG;
    }
    
    protocol_message_t msg = {
        .sequence_id = sequence_id,
        .type = type,
        .priority = priority,
        .payload_len = strnlen(payload, CMD_BUFFER_SIZE - 1),
        .timestamp = xTaskGetTickCount()
    };
    
    strncpy(msg.payload, payload, CMD_BUFFER_SIZE - 1);
    msg.payload[CMD_BUFFER_SIZE - 1] = '\0';
    
    // For critical messages, use non-blocking send
    TickType_t timeout = (priority == MSG_PRIORITY_CRITICAL) ? 0 : pdMS_TO_TICKS(10);
    
    if (xQueueSend(g_priority_queues[priority], &msg, timeout) != pdTRUE) {
        ESP_LOGW(TAG, "Failed to queue message seq:%lu type:%d priority:%d", sequence_id, type, priority);
        return ESP_ERR_TIMEOUT;
    }
    
    return ESP_OK;
}

esp_err_t send_command_response(const char* response, uint32_t sequence_id) {
    return send_prioritized_message(MSG_TYPE_COMMAND_RESPONSE, MSG_PRIORITY_HIGH, 
                                   response, sequence_id);
}

esp_err_t queue_data_message(const char* data) {
    uint32_t seq_id = get_next_sequence_id();
    return send_prioritized_message(MSG_TYPE_DATA_STREAM, MSG_PRIORITY_LOW, data, seq_id);
}

esp_err_t queue_status_message(const char* status) {
    uint32_t seq_id = get_next_sequence_id();
    return send_prioritized_message(MSG_TYPE_STATUS, MSG_PRIORITY_NORMAL, status, seq_id);
}

esp_err_t parse_command_with_sequence(const char* cmd, uint32_t* seq_id, char* command) {
    if (!cmd || !seq_id || !command) {
        return ESP_ERR_INVALID_ARG;
    }
    
    // Try to parse protocol v2 format: SEQ:COMMAND
    if (sscanf(cmd, "%lu:%255s", seq_id, command) == 2) {
        return ESP_OK;  // Protocol v2
    }
    
    // Fall back to protocol v1 format (no sequence)
    *seq_id = 0;
    strncpy(command, cmd, CMD_BUFFER_SIZE - 1);
    command[CMD_BUFFER_SIZE - 1] = '\0';
    return ESP_OK;
}

// Legacy function maintained for compatibility
void send_response(const char* response) {
    send_command_response(response, 0);  // seq_id = 0 for legacy
}

void send_data_line(void) {
    char buffer[RESP_BUFFER_SIZE];
    
    if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(10)) == pdTRUE) {
        snprintf(buffer, sizeof(buffer), 
                "%.1f,%.1f,%.3f,%.3f,%.3f",
                g_system_state.current_angle,
                g_system_state.target_angle,
                g_system_state.current_weight,
                g_system_state.current_force,
                g_system_state.current_torque);
        xSemaphoreGive(g_state_mutex);
        
        queue_data_message(buffer);
    }
}

void send_status(void) {
    char buffer[RESP_BUFFER_SIZE];
    
    if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(10)) == pdTRUE) {
        snprintf(buffer, sizeof(buffer),
                "ANGLE:%.1f,HOMED:%s,MOVING:%s,READY:%s",
                g_system_state.current_angle,
                g_system_state.motor_homed ? "YES" : "NO",
                g_system_state.motor_moving ? "YES" : "NO",
                g_system_state.system_ready ? "YES" : "NO");
        xSemaphoreGive(g_state_mutex);
        
        queue_status_message(buffer);
    }
}

static void process_command(const char* cmd) {
    char command[CMD_BUFFER_SIZE];
    uint32_t sequence_id = 0;
    
    // Parse command with optional sequence ID
    if (parse_command_with_sequence(cmd, &sequence_id, command) != ESP_OK) {
        ESP_LOGE(TAG, "Failed to parse command: %s", cmd);
        return;
    }
    
    // Remove newline characters from parsed command
    char* newline = strchr(command, '\n');
    if (newline) *newline = '\0';
    newline = strchr(command, '\r');
    if (newline) *newline = '\0';
    
    ESP_LOGI(TAG, "Processing command seq:%lu cmd:%s", sequence_id, command);
    
    if (strncmp(command, "INIT:", 5) == 0) {
        // INIT:B,100,1000,500
        char gearbox[8];
        int arm_length, speed, acc;
        
        if (sscanf(command + 5, "%7[^,],%d,%d,%d", gearbox, &arm_length, &speed, &acc) == 4) {
            // Update system configuration
            set_test_config(gearbox, arm_length, speed, acc);
            
            // Send motor commands to update stepper parameters
            motor_command_t speed_cmd = {.type = CMD_SET_SPEED, .value = (float)speed};
            motor_command_t accel_cmd = {.type = CMD_SET_ACCELERATION, .value = (float)acc};
            
            // Queue the commands to motor control task
            bool speed_ok = (xQueueSend(g_motor_command_queue, &speed_cmd, pdMS_TO_TICKS(100)) == pdTRUE);
            bool accel_ok = (xQueueSend(g_motor_command_queue, &accel_cmd, pdMS_TO_TICKS(100)) == pdTRUE);
            
            if (speed_ok && accel_ok) {
                send_command_response("OK:INITIALIZED", sequence_id);
                ESP_LOGI(TAG, "System initialized with speed=%d, acceleration=%d", speed, acc);
            } else {
                send_command_response("ERROR:MOTOR_CONFIG_FAILED", sequence_id);
                ESP_LOGE(TAG, "Failed to update motor parameters");
            }
        } else {
            send_command_response("ERROR:INVALID_INIT_FORMAT", sequence_id);
        }
    }
    else if (strcmp(command, "HOME") == 0) {
        motor_command_t cmd = {.type = CMD_HOME, .value = 0};
        if (xQueueSend(g_motor_command_queue, &cmd, pdMS_TO_TICKS(100)) == pdTRUE) {
            send_command_response("OK:HOMING", sequence_id);
        } else {
            send_command_response("ERROR:QUEUE_FULL", sequence_id);
        }
    }
    else if (strncmp(command, "MOVE:", 5) == 0) {
        float angle;
        if (sscanf(command + 5, "%f", &angle) == 1) {
            motor_command_t cmd = {.type = CMD_MOVE_TO_ANGLE, .value = angle};
            if (xQueueSend(g_motor_command_queue, &cmd, pdMS_TO_TICKS(100)) == pdTRUE) {
                send_command_response("OK:MOVING", sequence_id);
            } else {
                send_command_response("ERROR:QUEUE_FULL", sequence_id);
            }
        } else {
            send_command_response("ERROR:INVALID_ANGLE", sequence_id);
        }
    }
    else if (strcmp(command, "STOP") == 0) {
        motor_command_t cmd = {.type = CMD_STOP, .value = 0};
        xQueueSend(g_motor_command_queue, &cmd, 0);
        xEventGroupSetBits(g_event_group, EMERGENCY_STOP_BIT);
        send_prioritized_message(MSG_TYPE_COMMAND_RESPONSE, MSG_PRIORITY_CRITICAL, "OK:STOPPED", sequence_id);
    }
    else if (strcmp(command, "STATUS") == 0) {
        // Build status response directly and send as command response
        char buffer[RESP_BUFFER_SIZE];
        
        if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(10)) == pdTRUE) {
            snprintf(buffer, sizeof(buffer),
                    "ANGLE:%.1f,HOMED:%s,MOVING:%s,READY:%s",
                    g_system_state.current_angle,
                    g_system_state.motor_homed ? "YES" : "NO",
                    g_system_state.motor_moving ? "YES" : "NO",
                    g_system_state.system_ready ? "YES" : "NO");
            xSemaphoreGive(g_state_mutex);
            
            send_command_response(buffer, sequence_id);
        } else {
            send_command_response("ERROR:STATUS_UNAVAILABLE", sequence_id);
        }
    }
    else if (strcmp(command, "START_LOG") == 0) {
        if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(100)) == pdTRUE) {
            g_system_state.logging_enabled = true;
            xSemaphoreGive(g_state_mutex);
        }
        send_command_response("OK:LOGGING_STARTED", sequence_id);
    }
    else if (strcmp(command, "STOP_LOG") == 0) {
        if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(100)) == pdTRUE) {
            g_system_state.logging_enabled = false;
            xSemaphoreGive(g_state_mutex);
        }
        send_command_response("OK:LOGGING_STOPPED", sequence_id);
    }
    else if (strcmp(command, "READY") == 0) {
        if (is_system_ready()) {
            send_command_response("OK:READY", sequence_id);
        } else {
            send_command_response("ERROR:NOT_READY", sequence_id);
        }
    }
    // ===== HX711 control commands =====
    else if (strncmp(command, "TARE", 4) == 0) {
        uint32_t times = 10;
        const char *p = strchr(command, ':');
        if (p) sscanf(p+1, "%lu", &times);
        esp_err_t r = daq_load_cell_tare((uint8_t)times);
        if (r == ESP_OK) send_command_response("OK:TARED", sequence_id);
        else send_command_response("ERROR:TARE_FAILED", sequence_id);
    }
    else if (strncmp(command, "SET_SCALE:", 10) == 0) {
        float scale;
        if (sscanf(command + 10, "%f", &scale) == 1) {
            if (daq_load_cell_set_scale(scale) == ESP_OK) send_command_response("OK:SCALE_SET", sequence_id);
            else send_command_response("ERROR:SCALE_FAILED", sequence_id);
        } else {
            send_command_response("ERROR:INVALID_SCALE", sequence_id);
        }
    }
    else if (strncmp(command, "SET_OFFSET:", 11) == 0) {
        long offset;
        if (sscanf(command + 11, "%ld", &offset) == 1) {
            if (daq_load_cell_set_offset(offset) == ESP_OK) send_command_response("OK:OFFSET_SET", sequence_id);
            else send_command_response("ERROR:OFFSET_FAILED", sequence_id);
        } else {
            send_command_response("ERROR:INVALID_OFFSET", sequence_id);
        }
    }
    else if (strncmp(command, "SET_GAIN:", 9) == 0) {
        int gp;
        if (sscanf(command + 9, "%d", &gp) == 1 && (gp==1||gp==2||gp==3)) {
            if (daq_load_cell_set_gain((uint8_t)gp) == ESP_OK) send_command_response("OK:GAIN_SET", sequence_id);
            else send_command_response("ERROR:GAIN_FAILED", sequence_id);
        } else {
            send_command_response("ERROR:INVALID_GAIN", sequence_id);
        }
    }
    else if (strncmp(command, "READ_RAW", 8) == 0) {
        long raw;
        if (daq_load_cell_get_raw_average(3, &raw) == ESP_OK) {
            char buf[64];
            snprintf(buf, sizeof(buf), "OK:RAW:%ld", raw);
            send_command_response(buf, sequence_id);
        } else {
            send_command_response("ERROR:READ_RAW_FAILED", sequence_id);
        }
    }
    else if (strncmp(command, "READ_UNITS", 10) == 0) {
        float units;
        if (daq_load_cell_get_units(3, &units) == ESP_OK) {
            char buf[64];
            snprintf(buf, sizeof(buf), "OK:UNITS:%.6f", units);
            send_command_response(buf, sequence_id);
        } else {
            send_command_response("ERROR:READ_UNITS_FAILED", sequence_id);
        }
    }
    else if (strcmp(command, "HX_STATUS") == 0) {
        char buf[96];
        if (daq_load_cell_get_status(buf, sizeof(buf)) == ESP_OK) {
            char out[128];
            snprintf(out, sizeof(out), "OK:%s", buf);
            send_command_response(out, sequence_id);
        } else {
            send_command_response("ERROR:HX_STATUS_FAILED", sequence_id);
        }
    }
    else if (strcmp(command, "HX_PARAMS") == 0) {
        long off; float sc; uint8_t gp;
        if (daq_load_cell_get_params(&off, &sc, &gp) == ESP_OK) {
            char out[128];
            snprintf(out, sizeof(out), "OK:OFFSET:%ld,SCALE:%.6f,GAIN:%u", off, sc, gp);
            send_command_response(out, sequence_id);
        } else {
            send_command_response("ERROR:HX_PARAMS_FAILED", sequence_id);
        }
    }
    else {
        send_command_response("ERROR:UNKNOWN_COMMAND", sequence_id);
    }
}

// Protocol v2 message transmission with priority handling
static void transmit_message(const protocol_message_t* msg) {
    if (!msg) {
        return;
    }
    
    char formatted_msg[RESP_BUFFER_SIZE];
    
    // Format: SEQ:TYPE:PAYLOAD (no newline for printf)
    if (msg->sequence_id > 0) {
        snprintf(formatted_msg, sizeof(formatted_msg), "%lu:%d:%s", 
                msg->sequence_id, msg->type, msg->payload);
    } else {
        // Legacy format for backward compatibility
        snprintf(formatted_msg, sizeof(formatted_msg), "%s", msg->payload);
    }
    
    // Use printf instead of uart_write_bytes to avoid UART0 conflict
    // This ensures responses go to the same serial port as console output
    printf("%s\n", formatted_msg);
    fflush(stdout);
    
    ESP_LOGD(TAG, "TX seq:%lu type:%d payload:%s", 
            msg->sequence_id, msg->type, msg->payload);
}

void serial_protocol_task(void *pvParameters) {
    uint8_t data[BUF_SIZE];
    char cmd_buffer[CMD_BUFFER_SIZE];
    int cmd_pos = 0;
    protocol_message_t pending_msg;
    
    ESP_LOGI(TAG, "Serial protocol v%d task started", PROTOCOL_VERSION);
    
    while (1) {
        // Handle incoming commands (highest priority)
        int len = uart_read_bytes(UART_NUM, data, BUF_SIZE - 1, pdMS_TO_TICKS(10));
        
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
            
            // Yield after processing commands to prevent watchdog trigger
            taskYIELD();
        }
        
        // Process outgoing messages by priority - check each priority queue in order
        TickType_t msg_timeout = 0; // Use non-blocking for all priority levels
        bool message_sent = false;
        
        for (int priority = MSG_PRIORITY_CRITICAL; priority <= MSG_PRIORITY_LOW && !message_sent; priority++) {
            // Check the specific priority queue
            if (xQueueReceive(g_priority_queues[priority], &pending_msg, msg_timeout) == pdTRUE) {
                transmit_message(&pending_msg);
                message_sent = true;
                
                // Yield after transmitting message to prevent watchdog trigger
                taskYIELD();
            }
        }
        
        // Generate periodic data ONLY if logging is explicitly enabled (lowest priority)
        bool logging_enabled = false;
        if (xSemaphoreTake(g_state_mutex, 0) == pdTRUE) { // Non-blocking semaphore take
            logging_enabled = g_system_state.logging_enabled;
            xSemaphoreGive(g_state_mutex);
        }
        
        if (logging_enabled && !message_sent) {
            // Check for new sensor data (non-blocking)
            EventBits_t bits = xEventGroupGetBits(g_event_group);
            if (bits & DATA_READY_BIT) {
                xEventGroupClearBits(g_event_group, DATA_READY_BIT);
                send_data_line();
                
                // Yield after data processing to prevent watchdog trigger
                taskYIELD();
            }
        } else {
            // Clear DATA_READY_BIT even when logging is disabled to prevent accumulation
            EventBits_t bits = xEventGroupGetBits(g_event_group);
            if (bits & DATA_READY_BIT) {
                xEventGroupClearBits(g_event_group, DATA_READY_BIT);
            }
        }
        
        // Longer delay to ensure IDLE task gets CPU time
        vTaskDelay(pdMS_TO_TICKS(5));
    }
}