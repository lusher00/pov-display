// rotor angle from pulses on ENC_A
//
// slots = pulse positions per revolution. With missing = 1, one position has no magnet: the long
// gap is detected (period > 1.5 x the last slot period) and the pulse after it is angle 0, the
// same scheme as the 5-magnets-one-flipped pulley. With missing = 0 every pulse advances one slot
// and slot 0 is wherever counting started (slots = 1 is a single index pulse per rev).
// Between pulses the angle is extrapolated from the last slot period.
//
// Hub encoder disc: 32 pitches of 11.25 deg, two posts merged into one long post (31 posts), so
// ENC_A falling edges give 31 pulses and one double gap per rev: slots = 32, missing = 1.
// ENC_A and ENC_B are both counted on both edges (62 edges per rev each). A quadrature decoder
// on the two gives the net count (120 per rev: 4 counts are lost each time the long post passes
// a sensor) and the direction of rotation; a reversed direction reverses the angle.
#include <string.h>
#include "driver/gpio.h"
#include "esp_timer.h"
#include "esp_attr.h"
#include "soc/soc.h"
#include "soc/gpio_reg.h"
#include "freertos/FreeRTOS.h"
#include "povd.h"

static portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;
static volatile int64_t  t_last;        // time of last pulse, us
static volatile int32_t  slot_us;       // period of one slot, us (running average of 8, gaps excluded)
static volatile int      slot;          // slot index of the last pulse
static volatile bool     synced;
static volatile bool     have_last, last_gap;
static volatile int32_t  revs, edges_a, edges_b;   // signed: count down when turning the other way
static volatile int32_t  quad;          // net quadrature count
static volatile int      dir_acc, dir = 1;   // direction with hysteresis: +1 or -1
static volatile uint8_t  qstate;
static volatile bool     sim_on;        // set from cfg.sim_rpm outside the ISR: no float in an ISR

#define MIN_PERIOD_US 20                // ignore glitches closer than this

// Whole-revolution timing. The printed disc's posts are not evenly spaced, so one slot period is a
// noisy speed estimate. rpm comes from index-to-index time, and the angle of each slot's pulse is
// learned (time since the index / rev period, averaged over steady revolutions).
#define MAX_LEARN 64                    // learning is used when slots <= this
static volatile int64_t  t_idx;         // time of the last slot-0 pulse
static volatile int32_t  rev_us;        // last complete revolution, us (0 = none yet)
static volatile int      pulses_in_rev;
static int32_t           off_us[MAX_LEARN];     // this rev: time of slot k after slot 0 (ISR only)
static int32_t           last_off[MAX_LEARN];   // the last complete rev
static volatile int32_t  last_rev_us;
static volatile bool     rev_new;
static float             pos[MAX_LEARN];        // learned angle of slot k, fraction of a rev
static bool              learned;
static int               learned_dir, learned_slots;
static int32_t           prev_lr;

static void IRAM_ATTR pulse(int64_t now)
{
    portENTER_CRITICAL_ISR(&mux);
    int64_t d64 = now - t_last;
    int32_t dt = d64 > 0x7fffffffLL ? 0x7fffffff : (int32_t)d64;
    if (!have_last) {                       // first pulse since boot: only a time reference
        have_last = true;
        t_last = now;
        portEXIT_CRITICAL_ISR(&mux);
        return;
    }
    if (dt >= MIN_PERIOD_US) {
        t_last = now;
        if (dt > 1000000) {                                           // restarted after a stop: start over
            t_idx = 0; rev_us = 0; slot_us = 0;
            portEXIT_CRITICAL_ISR(&mux);
            return;
        }
        int slots = cfg.slots > 0 ? cfg.slots : 1;
        int expect = slots;
        bool index = false;
        if (cfg.missing && slots > 1) {
            expect = slots - 1;
            // gap: 2 pitches against the average pitch (1.6 x leaves room for uneven posts)
            // Two gaps in a row cannot happen: the average is too low, so take this period as the pitch.
            bool gap = slot_us > 0 && dt > slot_us + slot_us * 3 / 5;
            if (gap && last_gap) { gap = false; slot_us = dt; }
            last_gap = gap;
            if (gap) {                                            // this pulse is slot 0
                slot = 0;
                synced = true;
                revs += dir;
                index = true;
            } else {
                slot_us = slot_us > 0 ? slot_us + (dt - slot_us) / 8 : dt;
                if (++slot >= slots) { slot = 0; t_idx = 0; }        // lost the gap; resync at next one
            }
        } else {
            slot_us = slot_us > 0 ? slot_us + (dt - slot_us) / 8 : dt;
            if (++slot >= slots) { slot = 0; revs += dir; index = true; }
            synced = true;
        }
        if (index) {
            if (t_idx && pulses_in_rev == expect) {
                int64_t r64 = now - t_idx;
                if (r64 > 0 && r64 < 0x7fffffffLL) {
                    rev_us = (int32_t)r64;
                    if (slots <= MAX_LEARN) {
                        for (int k = 0; k < slots; k++) last_off[k] = off_us[k];
                        last_rev_us = rev_us;
                        rev_new = true;
                    }
                }
            }
            t_idx = now;
            pulses_in_rev = 1;
            off_us[0] = 0;
        } else if (t_idx) {
            int k = slot;
            if (k > 0 && k < MAX_LEARN) off_us[k] = (int32_t)(now - t_idx);
            pulses_in_rev++;
        }
    }
    portEXIT_CRITICAL_ISR(&mux);
}

// quadrature step: index = (previous AB << 2) | new AB
static DRAM_ATTR const int8_t QTAB[16] = {0, +1, -1, 0,  -1, 0, 0, +1,  +1, 0, 0, -1,  0, -1, +1, 0};

static inline void IRAM_ATTR quad_step(int a, int b)
{
    uint8_t st = (uint8_t)((a << 1) | b);
    int d = QTAB[(qstate << 2) | st];
    qstate = st;
    if (!d) return;
    quad += d;
    int acc = dir_acc + d;
    if (acc > 32) acc = 32;
    if (acc < -32) acc = -32;
    dir_acc = acc;
    if (acc > 8) dir = 1;
    else if (acc < -8) dir = -1;
}

// both pins are below 32: one register read gives both levels (no flash-resident call in the ISR)
#define ENC_LEVELS(a, b) do { uint32_t in_ = REG_READ(GPIO_IN_REG); \
                              a = (in_ >> PIN_ENC_A) & 1; b = (in_ >> PIN_ENC_B) & 1; } while (0)

static void IRAM_ATTR isr_a(void *arg)
{
    int a, b;
    ENC_LEVELS(a, b);
    quad_step(a, b);
    edges_a += dir;
    if (a) return;                      // angle timing uses the falling edge only
    // cfg.sim_rpm is a float; touching the FPU in an ISR panics on the S3 (coprocessor exception)
    if (!sim_on) pulse(esp_timer_get_time());
}

// internal pulse generator: one call per slot, the missing slot skipped
static esp_timer_handle_t sim_timer;
static int sim_slot;

static void sim_cb(void *arg)
{
    int slots = cfg.slots > 0 ? cfg.slots : 1;
    if (++sim_slot >= slots) sim_slot = 0;
    if (cfg.missing && slots > 1 && sim_slot == slots - 1) return;
    portENTER_CRITICAL(&mux);
    edges_a++;
    portEXIT_CRITICAL(&mux);
    pulse(esp_timer_get_time());
}

void angle_sim_update(void)
{
    if (!sim_timer) {
        esp_timer_create_args_t a = {.callback = sim_cb, .name = "sim_rpm"};
        esp_timer_create(&a, &sim_timer);
    }
    esp_timer_stop(sim_timer);
    sim_on = cfg.sim_rpm > 0;
    if (sim_on) {
        int slots = cfg.slots > 0 ? cfg.slots : 1;
        uint64_t us = (uint64_t)(60e6f / cfg.sim_rpm / slots);
        esp_timer_start_periodic(sim_timer, us < 50 ? 50 : us);
    }
}

static void IRAM_ATTR isr_b(void *arg)
{
    int a, b;
    ENC_LEVELS(a, b);
    quad_step(a, b);
    edges_b += dir;
}

void angle_init(void)
{
    gpio_config_t io = {
        .pin_bit_mask = (1ULL << PIN_ENC_A) | (1ULL << PIN_ENC_B),
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,   // pull-ups are on the board (JP2)
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_ANYEDGE,      // both edges on both inputs
    };
    gpio_config(&io);
    qstate = (uint8_t)((gpio_get_level(PIN_ENC_A) << 1) | gpio_get_level(PIN_ENC_B));
    gpio_install_isr_service(ESP_INTR_FLAG_IRAM);
    gpio_isr_handler_add(PIN_ENC_A, isr_a, NULL);
    gpio_isr_handler_add(PIN_ENC_B, isr_b, NULL);
    angle_sim_update();
}

void angle_zero(void)
{
    portENTER_CRITICAL(&mux);
    revs = 0; edges_a = 0; edges_b = 0; quad = 0;
    portEXIT_CRITICAL(&mux);
}

void angle_get(angle_t *a)
{
    int64_t now = esp_timer_get_time();
    portENTER_CRITICAL(&mux);
    int64_t tl = t_last;
    int32_t sp = slot_us;
    int s = slot;
    bool sy = synced;
    a->revs = revs;
    a->enc_a_edges = edges_a;
    a->enc_b_edges = edges_b;
    a->quad_count = quad;
    int d = dir;
    a->dir = d;
    int32_t rv = rev_us;
    int32_t buf[MAX_LEARN];
    int32_t lr = 0;
    int slots = cfg.slots > 0 ? cfg.slots : 1;
    if (rev_new && slots <= MAX_LEARN) {
        for (int k = 0; k < slots; k++) buf[k] = last_off[k];
        lr = last_rev_us;
        rev_new = false;
    }
    portEXIT_CRITICAL(&mux);

    // learn the slot angles from a steady revolution (within 2 % of the one before)
    if (learned && (learned_dir != d || learned_slots != slots)) learned = false;
    if (lr > 0) {
        int32_t diff = lr > prev_lr ? lr - prev_lr : prev_lr - lr;
        if (prev_lr > 0 && diff < lr / 50) {
            for (int k = 0; k < slots; k++) {
                if (cfg.missing && slots > 1 && k == slots - 1) continue;    // no pulse there
                float target = (float)buf[k] / (float)lr;
                pos[k] = learned ? pos[k] + 0.1f * (target - pos[k]) : target;
            }
            learned = true;
            learned_dir = d;
            learned_slots = slots;
        }
        prev_lr = lr;
    }

    int64_t since = now - tl;
    // stopped: no pulse for 3 slot periods, or slower than 30 rpm
    bool stopped = sp <= 0 || since > 3LL * sp || (int64_t)sp * slots > 2000000;
    a->valid = sy && !stopped;
    if (stopped || sp <= 0) a->rpm = 0;
    else if (rv > 0) a->rpm = 60e6f / (float)rv;                   // index to index
    else a->rpm = 60e6f / ((float)sp * slots);                     // first revolution: one slot period
    if (!a->valid) { a->frac = 0; return; }
    float frac;
    if (learned && rv > 0 && s >= 0 && s < slots) {
        int n = s + 1;
        if (cfg.missing && slots > 1 && n == slots - 1) n = slots;  // the next pulse is the index
        float next = n >= slots ? 1.0f : pos[n];
        frac = pos[s] + (float)since / (float)rv;
        if (frac > next) frac = next;
        if (frac >= 1.0f) frac = 0.9999f;
    } else {
        float f = (float)since / (float)sp;
        // the slot before the missing one may run two periods before the next pulse
        float fmax = (cfg.missing && s == slots - 2) ? 1.999f : 0.999f;
        if (f > fmax) f = fmax;
        frac = ((float)s + f) / (float)slots;
    }
    if (frac >= 1.0f) frac -= 1.0f;
    if (d < 0 && !sim_on) frac = frac > 0 ? 1.0f - frac : 0;   // turning the other way
    a->frac = frac;
}
