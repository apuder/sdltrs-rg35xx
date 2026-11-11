#ifndef RG35XX_SYSTEM_POWER_HPP
#define RG35XX_SYSTEM_POWER_HPP

#include <SDL.h>
#include <cstdint>
#include <memory>

namespace rg35xx {

// Sleep on release of a fresh press; never on repeats or a wake-up release.
class PowerButton {
public:
    PowerButton();
    bool key(int value, std::uint32_t now);
    void reset();
    void resumed(std::uint32_t now);
private:
    bool held_;
    bool cooling_down_;
    std::uint32_t ready_at_;
};

class SystemPower {
public:
    SystemPower();
    ~SystemPower();
    bool handleSDLEvent(const SDL_Event& event, std::uint32_t now);
    bool sleepRequested(std::uint32_t now);
    void suspend();
private:
    struct Device;
    std::unique_ptr<Device> device_;
};

} // namespace rg35xx
#endif
