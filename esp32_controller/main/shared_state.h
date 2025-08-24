#ifndef SHARED_STATE_H
#define SHARED_STATE_H

#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/queue.h"
#include "freertos/event_groups.h"

// Event group bits
#define MOTOR_HOMED_BIT         BIT0
#define MOTOR_MOVE_COMPLETE_BIT BIT1
#define DATA_READY_BIT          BIT2
#define EMERGENCY_STOP_BIT      BIT3

// Command types for motor control
typedef enum {
    CMD_HOME,
    CMD_MOVE_TO_ANGLE,
    CMD_STOP,
    CMD_SET_SPEED,
    CMD_SET_ACCELERATION
} motor_command_type_t;

typedef struct {
    motor_command_type_t type;
    float value;  // angle for MOVE_TO_ANGLE, speed for SET_SPEED, etc.
} motor_command_t;

// Shared system state
typedef struct {
    // Motor state
    float current_angle;
    float target_angle;
    bool motor_homed;
    bool motor_moving;
    
    // Load cell data
    float current_weight;
    float current_force;
    float current_torque;
    
    // Test configuration
    char gearbox_type[2];
    int arm_length_mm;
    int max_speed;
    int max_acceleration;
    bool logging_enabled;
    
    // System status
    bool system_ready;
    char error_message[128];
} system_state_t;

// Global variables
extern system_state_t g_system_state;
extern SemaphoreHandle_t g_state_mutex;
extern QueueHandle_t g_motor_command_queue;
extern EventGroupHandle_t g_event_group;

#ifdef __cplusplus
extern "C" {
#endif

// Function prototypes
esp_err_t shared_state_init(void);
void update_motor_state(float angle, bool homed, bool moving);
void update_load_cell_data(float weight, float force, float torque);
void set_test_config(const char* gearbox, int arm_length, int speed, int acc);
bool is_system_ready(void);
bool is_system_ready_for_movement(void);
void set_error(const char* error_msg);
void clear_error(void);

#ifdef __cplusplus
}
#endif

#endif