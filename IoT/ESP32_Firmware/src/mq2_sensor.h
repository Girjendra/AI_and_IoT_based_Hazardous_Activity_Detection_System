#pragma once

#include <Arduino.h>

#include "sensor_types.h"

class Mq2Sensor {
public:
    void begin();
    Mq2Reading read() const;
    bool isWarmupComplete() const;
    unsigned long warmupRemainingMs() const;

private:
    unsigned long startedAtMs_ = 0;
};
