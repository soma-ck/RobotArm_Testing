idf_component_register(SRCS "main.c"
                             "motor_control.c"
                             "data_acquisition.c" 
                             "serial_protocol.c"
                             "shared_state.c"
                    INCLUDE_DIRS "."
                    PRIV_REQUIRES "hx711" "esp_wifi" "nvs_flash" "stepper")