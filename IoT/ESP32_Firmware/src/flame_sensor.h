#pragma once

#include "sensor_types.h"

class FlameSensor {
public:
    void begin();
    FlameReading read() const;
};
