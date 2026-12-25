#pragma once

#include <Arduino.h>

class OutputController {
public:
    void begin();
    void setRedLed(bool on);
    void setYellowLed(bool on);
    void setGreenLed(bool on);
    void setBuzzer(bool on);
    void allOff();

private:
    void setLed(uint8_t pin, bool on);
};
