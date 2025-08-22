#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_system.h"
#include "esp_log.h"
#include "esp_wifi.h"
#include "esp_sntp.h"
#include "nvs_flash.h"
#include "lwip/err.h"
#include "lwip/sys.h"

#include "shared_state.h"
#include "serial_protocol.h"
#include "motor_control.h"
#include "data_acquisition.h"

static const char *TAG = "MAIN";

// WiFi credentials - TODO: Move to Kconfig/sdkconfig or environment variables for production
// These are hardcoded for testing but should not be committed in production code
#define WIFI_SSID      "BELL446"
#define WIFI_PASS      "iEEE2023?"
#define WIFI_MAXIMUM_RETRY  5

static int s_retry_num = 0;

static void event_handler(void* arg, esp_event_base_t event_base,
                         int32_t event_id, void* event_data)
{
    if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_STA_DISCONNECTED) {
        if (s_retry_num < WIFI_MAXIMUM_RETRY) {
            esp_wifi_connect();
            s_retry_num++;
            ESP_LOGI(TAG, "retry to connect to the AP");
        } else {
            ESP_LOGI(TAG,"connect to the AP fail");
        }
    } else if (event_base == IP_EVENT && event_id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t* event = (ip_event_got_ip_t*) event_data;
        ESP_LOGI(TAG, "got ip:" IPSTR, IP2STR(&event->ip_info.ip));
        s_retry_num = 0;
    }
}

void wifi_init_sta(void)
{
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();

    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));

    esp_event_handler_instance_t instance_any_id;
    esp_event_handler_instance_t instance_got_ip;
    ESP_ERROR_CHECK(esp_event_handler_instance_register(WIFI_EVENT,
                                                        ESP_EVENT_ANY_ID,
                                                        &event_handler,
                                                        NULL,
                                                        &instance_any_id));
    ESP_ERROR_CHECK(esp_event_handler_instance_register(IP_EVENT,
                                                        IP_EVENT_STA_GOT_IP,
                                                        &event_handler,
                                                        NULL,
                                                        &instance_got_ip));

    wifi_config_t wifi_config = {
        .sta = {
            .ssid = WIFI_SSID,
            .password = WIFI_PASS,
            .threshold.authmode = WIFI_AUTH_WPA2_PSK,
            .pmf_cfg = {
                .capable = true,
                .required = false
            },
        },
    };
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA) );
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi_config) );
    ESP_ERROR_CHECK(esp_wifi_start() );

    ESP_LOGI(TAG, "wifi_init_sta finished.");
}

void time_sync_notification_cb(struct timeval *tv)
{
    ESP_LOGI(TAG, "Notification of a time synchronization event");
}

static void initialize_sntp(void)
{
    ESP_LOGI(TAG, "Initializing SNTP");
    esp_sntp_setoperatingmode(SNTP_OPMODE_POLL);
    esp_sntp_setservername(0, "pool.ntp.org");
    esp_sntp_set_time_sync_notification_cb(time_sync_notification_cb);
    esp_sntp_init();
    
    // wait for time to be set
    time_t now = 0;
    struct tm timeinfo = { 0 };
    int retry = 0;
    const int retry_count = 10;
    
    while (sntp_get_sync_status() == SNTP_SYNC_STATUS_RESET && ++retry < retry_count) {
        ESP_LOGI(TAG, "Waiting for system time to be set... (%d/%d)", retry, retry_count);
        vTaskDelay(2000 / portTICK_PERIOD_MS);
    }
    
    time(&now);
    localtime_r(&now, &timeinfo);
    ESP_LOGI(TAG, "Time synchronized");
}

void app_main(void)
{
    ESP_LOGI(TAG, "Robot Arm Controller Starting...");
    
    // Initialize NVS
    esp_err_t ret = nvs_flash_init();
    if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
      ESP_ERROR_CHECK(nvs_flash_erase());
      ret = nvs_flash_init();
    }
    ESP_ERROR_CHECK(ret);
    
    // Initialize shared state
    ESP_ERROR_CHECK(shared_state_init());
    
    // Initialize serial protocol
    ESP_ERROR_CHECK(serial_protocol_init());
    
    // Initialize WiFi
    wifi_init_sta();
    
    // Wait a bit for WiFi connection
    vTaskDelay(pdMS_TO_TICKS(5000));
    
    // Initialize time synchronization
    initialize_sntp();
    
    // Set timezone to Montreal (GMT-4 with DST)
    setenv("TZ", "EST5EDT,M3.2.0/2,M11.1.0", 1);
    tzset();
    
    ESP_LOGI(TAG, "Creating tasks on both cores...");
    
    // Create motor control task on Core 0 (PRO CPU)
    xTaskCreatePinnedToCore(
        motor_control_task,     // Task function
        "motor_control",        // Task name
        4096,                   // Stack size
        NULL,                   // Parameters
        5,                      // Priority (high for real-time control)
        NULL,                   // Task handle
        0                       // Core 0 (PRO CPU)
    );
    
    // Create data acquisition task on Core 1 (APP CPU)
    xTaskCreatePinnedToCore(
        data_acquisition_task,  // Task function
        "data_acquisition",     // Task name
        4096,                   // Stack size
        NULL,                   // Parameters
        4,                      // Priority
        NULL,                   // Task handle
        1                       // Core 1 (APP CPU)
    );
    
    // Create serial protocol task on Core 1 (APP CPU)
    xTaskCreatePinnedToCore(
        serial_protocol_task,   // Task function
        "serial_protocol",      // Task name
        8192,                   // Stack size (increased for command processing)
        NULL,                   // Parameters
        3,                      // Priority
        NULL,                   // Task handle
        1                       // Core 1 (APP CPU)
    );
    
    // Wait for system initialization
    vTaskDelay(pdMS_TO_TICKS(2000));
    
    // Mark system as ready
    if (xSemaphoreTake(g_state_mutex, pdMS_TO_TICKS(1000)) == pdTRUE) {
        g_system_state.system_ready = true;
        xSemaphoreGive(g_state_mutex);
    }
    
    ESP_LOGI(TAG, "System initialization complete");
    ESP_LOGI(TAG, "Core 0: Motor Control Task");
    ESP_LOGI(TAG, "Core 1: Data Acquisition + Serial Protocol Tasks");
    ESP_LOGI(TAG, "Ready for commands...");
    
    // Main task can now delete itself or do periodic maintenance
    while (1) {
        // Periodic system health check
        if (!is_system_ready()) {
            ESP_LOGW(TAG, "System not ready - checking for errors");
        }
        
        vTaskDelay(pdMS_TO_TICKS(10000));  // 10 second health check
    }
}