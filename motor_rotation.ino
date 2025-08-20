//MOTOR ROTATION-----------------------------------------------------------

#include <AccelStepper.h>

#define DIR_PIN             12
#define PULSE_PIN           14
#define LIMIT_PIN           27
#define STEPS_PER_REV       800.0
#define REDUCTION           18.0
#define STEPS_PER_DEGREE    (STEPS_PER_REV / 360.0 * REDUCTION)

void go_to_limit_switch(void);
 bool running = true;

//Taking input from the user:
String gearBox;
int armLength;
int maxSpeed;
int maxAcc;
int angle;
String uniqueId;

AccelStepper motor1(AccelStepper::DRIVER, PULSE_PIN, DIR_PIN);

void test_parameters(void){
  Serial.print("Which GearBox is it? (B/T)\n");
  while(Serial.available() == 0){}
  gearBox = Serial.readString();
  Serial.print("You selected: ");
  Serial.print(gearBox);
  gearBox.trim();

  delay(1000);

  Serial.print("Enter the Arm Length(mm): \n");
  while(Serial.available() == 0){}
  armLength = Serial.readString().toInt();
  Serial.print("Arm length entered: ");
  Serial.println(armLength);

  delay(1000);

  Serial.print("Enter the Max Speed: \n");
  while(Serial.available() == 0){}
  maxSpeed = Serial.readString().toInt();
  Serial.print("Max speed entered: ");
  Serial.println(maxSpeed);

  delay(1000);

  Serial.print("Enter the max Acc: \n");
  while(Serial.available() == 0){}
  maxAcc = Serial.readString().toInt();
  Serial.print("Max Acc entered: ");
  Serial.println(maxAcc);

  delay(1000);

  Serial.print("Enter the angle: \n");
  while(Serial.available() == 0){}
  angle = Serial.readString().toInt();
  Serial.print("Angle entered: ");
  Serial.println(angle);

  uniqueId = (gearBox + "_" + (String)armLength + "_" + (String)maxSpeed + "_" + (String)maxAcc + "_" + (String)angle);
  Serial.println("Test id Generated: ");
  Serial.print(uniqueId);

  go_to_limit_switch();
  motor1.run();

  delay(3000);

  motor1.setMaxSpeed(maxSpeed);
  motor1.setAcceleration(maxAcc);
  motor1.move(angle * STEPS_PER_DEGREE);

  while(true){
    motor1.run();
  }

}


void setup() {
  Serial.begin(115200);
  while(!Serial);

  pinMode(DIR_PIN, OUTPUT);
  pinMode(PULSE_PIN, OUTPUT);
  pinMode(LIMIT_PIN, INPUT_PULLUP);

  motor1.setMaxSpeed(1000);
  motor1.setAcceleration(500);

}


void loop(){ 
  test_parameters();
  motor1.setCurrentPosition(0);
  delay(3000);
}

void go_to_limit_switch(void) {
  motor1.setSpeed(400);  // Constant speed
  while (digitalRead(LIMIT_PIN) == HIGH) { 
    // HIGH = not pressed, LOW = pressed
    motor1.runSpeed();
  }
  motor1.setSpeed(0);
}

