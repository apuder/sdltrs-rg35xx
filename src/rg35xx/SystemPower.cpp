#include "SystemPower.hpp"

#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#ifdef __linux__
#include <fcntl.h>
#include <linux/input.h>
#include <sys/ioctl.h>
#include <unistd.h>
#endif

namespace rg35xx {

PowerButton::PowerButton() : held_(false), cooling_down_(false), ready_at_(0) {}

void PowerButton::reset() { held_ = false; }

void PowerButton::resumed(std::uint32_t now)
{
    reset();
    cooling_down_ = true;
    ready_at_ = now + 300;
}

bool PowerButton::key(int value, std::uint32_t now)
{
    if (value != 0 && value != 1) return false;
    if (cooling_down_) {
        if (static_cast<std::int32_t>(now - ready_at_) < 0) return false;
        cooling_down_ = false;
    }
    if (value == 1) {
        held_ = true;
        return false;
    }
    const bool sleep = held_;
    reset();
    return sleep;
}

#ifdef __linux__
struct SystemPower::Device {
    int input_fd;
    PowerButton button;
    bool pending;
    bool sync_lost;

    Device() : input_fd(-1), pending(false), sync_lost(false) {}
    ~Device() { if (input_fd >= 0) close(input_fd); }

    void openInput()
    {
        for (int i = 0; i < 64; ++i) {
            char path[64];
            std::snprintf(path, sizeof(path), "/dev/input/event%d", i);
            const int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
            if (fd < 0) continue;
            unsigned char bits[(KEY_MAX + 8) / 8] = {};
            if (ioctl(fd, EVIOCGBIT(EV_KEY, sizeof(bits)), bits) >= 0 &&
                (bits[KEY_POWER / 8] & (1 << (KEY_POWER % 8)))) {
                input_fd = fd;
                std::fprintf(stderr, "SDLTRS RG35XX: system power button on %s\n", path);
                return;
            }
            close(fd);
        }
        std::fprintf(stderr, "SDLTRS RG35XX: no readable power evdev device; using SDL power key\n");
    }

    void poll(std::uint32_t now, bool discard = false)
    {
        if (input_fd < 0) return;
        for (int i = 0; i < 128; ++i) {
            input_event event;
            const ssize_t length = read(input_fd, &event, sizeof(event));
            if (length < 0 && errno == EINTR) continue;
            if (length < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) break;
            if (length != sizeof(event)) {
                std::fprintf(stderr, "SDLTRS RG35XX: lost power input device\n");
                close(input_fd);
                input_fd = -1;
                button.reset();
                pending = false;
                break;
            }
            if (event.type == EV_SYN && event.code == SYN_DROPPED) {
                button.reset();
                pending = false;
                sync_lost = true;
            }
            if (sync_lost) {
                if (event.type == EV_SYN && event.code == SYN_REPORT) sync_lost = false;
                continue;
            }
            if (!discard && event.type == EV_KEY && event.code == KEY_POWER &&
                button.key(event.value, now)) pending = true;
        }
    }
};
#else
struct SystemPower::Device {};
#endif

SystemPower::SystemPower()
{
#ifdef __linux__
    const char* mode = std::getenv("SDLTRS_RG35XX_POWER");
    if (mode && std::strcmp(mode, "off") == 0) return;
    // StockOS handles power in its menu/emulators, rather than a system daemon.
    // Other Linux hosts and firmware must retain their own power-key handling.
    if (access("/mnt/vendor/oem/board.ini", F_OK) != 0 ||
        access("/sys/power/state", W_OK) != 0) return;
    FILE* state = std::fopen("/sys/power/state", "r");
    if (!state) return;
    char modes[128] = {};
    bool supports_mem = false;
    while (std::fscanf(state, "%127s", modes) == 1)
        if (std::strcmp(modes, "mem") == 0) supports_mem = true;
    std::fclose(state);
    if (!supports_mem) return;
    device_.reset(new Device());
    device_->openInput();
#endif
}

SystemPower::~SystemPower() {}

bool SystemPower::handleSDLEvent(const SDL_Event& event, std::uint32_t now)
{
#ifdef __linux__
    if (!device_) return false;
    if ((event.type == SDL_KEYDOWN || event.type == SDL_KEYUP) &&
        (event.key.keysym.sym == SDLK_POWER || event.key.keysym.sym == SDLK_SLEEP)) {
        // Use evdev when available; SDL can report the same physical press.
        if (device_->input_fd < 0 && !event.key.repeat &&
            device_->button.key(event.type == SDL_KEYDOWN ? 1 : 0, now))
            device_->pending = true;
        return true;
    }
#else
    (void)event;
    (void)now;
#endif
    return false;
}

bool SystemPower::sleepRequested(std::uint32_t now)
{
#ifdef __linux__
    if (device_) {
        device_->poll(now);
        const bool pending = device_->pending;
        device_->pending = false;
        return pending;
    }
#else
    (void)now;
#endif
    return false;
}

void SystemPower::suspend()
{
#ifdef __linux__
    if (!device_) return;
    const int fd = open("/sys/power/state", O_WRONLY | O_CLOEXEC);
    if (fd < 0) {
        std::fprintf(stderr, "SDLTRS RG35XX: cannot open sleep control: %s\n", std::strerror(errno));
        return;
    }
    const bool audio_playing = SDL_GetAudioStatus() == SDL_AUDIO_PLAYING;
    if (audio_playing) SDL_PauseAudio(1);
    // Same suspend-to-RAM operation as StockOS pwr_new.sh. No poweroff or reset.
    std::fflush(NULL);
    sync();
    std::fprintf(stderr, "SDLTRS RG35XX: entering deep sleep\n");
    const ssize_t written = write(fd, "mem", 3); // Returns when the console wakes.
    const int saved_errno = errno;
    close(fd);
    if (written != 3)
        std::fprintf(stderr, "SDLTRS RG35XX: deep sleep failed: %s\n",
                     std::strerror(written < 0 ? saved_errno : EIO));
    device_->poll(SDL_GetTicks(), true); // Drop the press used to wake the console.
    device_->button.resumed(SDL_GetTicks());
    device_->pending = false;
    if (audio_playing) SDL_PauseAudio(0);
#endif
}

} // namespace rg35xx
