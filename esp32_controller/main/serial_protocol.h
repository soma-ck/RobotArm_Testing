#ifndef SERIAL_PROTOCOL_H
#define SERIAL_PROTOCOL_H

#include "esp_err.h"

// Response codes
#define RESP_OK             "OK"
#define RESP_ERROR          "ERROR"
#define RESP_READY          "READY"
#define RESP_MOVING         "MOVING"
#define RESP_COMPLETE       "COMPLETE"
#define RESP_DATA           "DATA"
#define RESP_STATUS         "STATUS"

// Command buffer size
#define CMD_BUFFER_SIZE     256
#define RESP_BUFFER_SIZE    512

esp_err_t serial_protocol_init(void);
void serial_protocol_task(void *pvParameters);
void send_response(const char* response);
void send_data_line(void);
void send_status(void);

#endif