// 1. BLYNK CREDENTIALS (MUST BE AT THE VERY TOP!)
#define BLYNK_TEMPLATE_ID "TMPL3Tg4OCjcr"
#define BLYNK_TEMPLATE_NAME "motor health"
#define BLYNK_AUTH_TOKEN "G9VH6GkL1f3fMSC5r74RAJc5N-AWpnps"
#define BLYNK_PRINT Serial

#include <WiFi.h>
#include <WebServer.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <BlynkSimpleEsp32.h>

// --- WIFI & PYTHON SERVER ---
const char* ssid = "SAI6";
const char* password = "SAI@12345";
const char* python_server_url = "http://172.31.99.46:5000/api/telemetry"; // CHANGE YOUR IP!

#define TEMP_PIN 13
#define CURRENT_PIN 34
#define VIB_PIN 27
#define SOUND_PIN 33
#define RELAY_PIN 32 
OneWire oneWire(TEMP_PIN);
DallasTemperature sensors(&oneWire);
WebServer server(80);

float temperatureC = 0.0;
float currentRMS = 0.0;
float vibrationPPS = 0.0;
float sound_dB = 0.0; 

bool isMotorRunning = false; 

unsigned long lastUpdateCycle = 0; 
unsigned long pulseCount = 0;
bool lastVibState = LOW;

void turnMotorON() {
  isMotorRunning = true;
  pinMode(RELAY_PIN, OUTPUT);
  digitalWrite(RELAY_PIN, LOW);
  Serial.println(">>> RELAY ON (GND connected) -> MOTOR RUNNING <<<");
}

void turnMotorOFF() {
  isMotorRunning = false;
  pinMode(RELAY_PIN, INPUT); 
  Serial.println(">>> RELAY OFF (Wire disconnected virtually) -> MOTOR STOPPED <<<");
}

void setup() {
  Serial.begin(115200);
  delay(1000); 
  Serial.println("\n--- ESP32 Motor Health Monitor Starting ---");
  
  turnMotorOFF(); 
  
  pinMode(VIB_PIN, INPUT);
  pinMode(SOUND_PIN, INPUT); 
  pinMode(CURRENT_PIN, INPUT); 
  
  sensors.begin();
  
  Serial.print("Connecting to WiFi: ");
  Serial.println(ssid);
  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWiFi Connected! IP: " + WiFi.localIP().toString());
  
  Blynk.config(BLYNK_AUTH_TOKEN);

  server.on("/api/relay/off", []() {
    turnMotorOFF(); 
    server.send(200, "text/plain", "Motor OFF");
    Blynk.virtualWrite(V4, "OFF");
  });
  
  server.on("/api/relay/on", []() {
    turnMotorON(); 
    server.send(200, "text/plain", "Motor ON");
    Blynk.virtualWrite(V4, "ON");
  });

  server.begin();
  Serial.println("Web Server Started.");
}

float calculate_dB() {
  unsigned long startMillis = millis();
  int signalMax = 0;
  int signalMin = 4095;
  
  while (millis() - startMillis < 50) {
    int sample = analogRead(SOUND_PIN);
    if (sample > signalMax) signalMax = sample;
    if (sample < signalMin) signalMin = sample;
  }
  
  int peakToPeak = signalMax - signalMin;
  if (peakToPeak < 15) {
      peakToPeak = 15; 
  }
  
  float dB = 25.0 * log10(peakToPeak) + 5.0; 
  if (dB < 30.0) dB = 30.0;
  if (dB > 120.0) dB = 120.0;
  
  return dB;
}

void readSensors() {
  sensors.requestTemperatures();
  temperatureC = sensors.getTempCByIndex(0);
  if (temperatureC < 0) temperatureC = 0.0; 
  
  int currentRaw = analogRead(CURRENT_PIN);
  currentRMS = (currentRaw / 4095.0) * 3.3 * 20.0; 
  if(currentRMS < 0.1) currentRMS = 0.0;
  
  sound_dB = calculate_dB();
}

void loop() {
  Blynk.run();
  server.handleClient(); 
  
  bool currentVibState = digitalRead(VIB_PIN);
  if (currentVibState == HIGH && lastVibState == LOW) {
      pulseCount++;
  }
  lastVibState = currentVibState;

  if (millis() - lastUpdateCycle >= 800) {
    lastUpdateCycle = millis();
    
    vibrationPPS = pulseCount * 1.25; 
    pulseCount = 0; 
    
    readSensors();

    Serial.println("-----------------------------------");
    Serial.print("Temp : "); Serial.print(temperatureC); Serial.println(" C");
    Serial.print("Curr : "); Serial.print(currentRMS); Serial.println(" A");
    Serial.print("Vib  : "); Serial.print(vibrationPPS); Serial.println(" PPS");
    Serial.print("Sound: "); Serial.print(sound_dB); Serial.println(" dB"); 
    Serial.print("Relay: "); Serial.println(isMotorRunning ? "ON (Motor Running)" : "OFF (Motor Stopped)");

    if (WiFi.status() == WL_CONNECTED) {
      HTTPClient http;
      http.begin(python_server_url);
      http.addHeader("Content-Type", "application/json");

      StaticJsonDocument<200> doc;
      doc["temperature_c"] = temperatureC;
      doc["current_rms"] = currentRMS;
      doc["vibration_pps"] = vibrationPPS;
      doc["sound_level"] = sound_dB; 
      doc["relay_on"] = isMotorRunning;
      doc["esp32_ip"] = WiFi.localIP().toString();

      String requestBody;
      serializeJson(doc, requestBody);
      http.POST(requestBody);
      http.end();
      
      Blynk.virtualWrite(V0, temperatureC);
      Blynk.virtualWrite(V1, currentRMS);
      Blynk.virtualWrite(V2, vibrationPPS);
      Blynk.virtualWrite(V3, sound_dB); 
    }
  }
}