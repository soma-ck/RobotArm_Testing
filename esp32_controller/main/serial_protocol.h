#ifndef SERIAL_PROTOCOL_H
#define SERIAL_PROTOCOL_H

#include <stddef.h>
#include "esp_err.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"

// Buffer sizes
#define CMD_BUFFER_SIZE     256
#define RESP_BUFFER_SIZE    512
#define MSG_QUEUE_SIZE      20

// Message types for protocol v2
typedef enum {
    MSG_TYPE_COMMAND_RESPONSE = 0,
    MSG_TYPE_DATA_STREAM = 1,
    MSG_TYPE_STATUS = 2,
    MSG_TYPE_ERROR = 3
} message_type_t;

// Message priorities
typedef enum {
    MSG_PRIORITY_CRITICAL = 0,  // Emergency stops, errors
    MSG_PRIORITY_HIGH = 1,      // Command responses
    MSG_PRIORITY_NORMAL = 2,    // Status updates
    MSG_PRIORITY_LOW = 3        // Data streaming
} message_priority_t;

// Protocol message structure
typedef struct {
    uint32_t sequence_id;
    message_type_t type;
    message_priority_t priority;
    char payload[CMD_BUFFER_SIZE];
    size_t payload_len;
    TickType_t timestamp;
} protocol_message_t;

// Response codes
#define RESP_OK             "OK"
#define RESP_ERROR          "ERROR"
#define RESP_READY          "READY"
#define RESP_MOVING         "MOVING"
#define RESP_COMPLETE       "COMPLETE"
#define RESP_DATA           "DATA"
#define RESP_STATUS         "STATUS"

// Protocol v2 format: SEQ:TYPE:PAYLOAD
#define PROTOCOL_VERSION    2
#define MAX_SEQUENCE_ID     0xFFFFFFFF

// Core functions
esp_err_t serial_protocol_init(void);
void serial_protocol_task(void *pvParameters);

// Protocol v2 functions
esp_err_t send_prioritized_message(message_type_t type, message_priority_t priority, 
                                  const char* payload, uint32_t sequence_id);
esp_err_t send_command_response(const char* response, uint32_t sequence_id);
esp_err_t queue_data_message(const char* data);
esp_err_t queue_status_message(const char* status);

// Legacy functions (maintained for compatibility)
void send_response(const char* response);
void send_data_line(void);
void send_status(void);

// Message processing
uint32_t get_next_sequence_id(void);
esp_err_t parse_command_with_sequence(const char* cmd, uint32_t* seq_id, char* command);

// Global message queue
extern QueueHandle_t g_message_queue;

#endif