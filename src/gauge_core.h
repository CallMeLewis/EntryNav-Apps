#ifndef BOOSTDECK_CORE_H
#define BOOSTDECK_CORE_H
/* The apps' side of BoostDeck's frame: reading it, how fresh each reading is, and its display units. The worker that
   sends it is rust/boostdeck-collector, with the frame format in rust/ena-diag/src/gauge.rs. */
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
enum { BD_BOOST, BD_AFR, BD_TIMING, BD_IAT, BD_TRANS, BD_RAIL, BD_OIL, BD_COOLANT, BD_COUNT };
enum { BD_MAX_PACKET = 512, BD_STALE_MS = 2500, BD_TEMP_STALE_MS = 3500,
       BD_UDP_PORT = 42860 };
typedef struct {
    uint32_t seq;
    unsigned demo, valid;
    uint64_t sent_ms; /* sender CLOCK_MONOTONIC, shared by processes on the head unit */
    double value[BD_COUNT]; /* psi, gasoline-equivalent AFR, degrees, C, C, bar, bar, C */
    unsigned age_ms[BD_COUNT];
} bd_frame;
uint64_t bd_mono_ms(void);
int bd_parse(const char *data, size_t len, bd_frame *out);
int bd_is_fresh(const bd_frame *f, unsigned i, uint64_t elapsed_ms);
double bd_display_value(unsigned i, double value, int metric);
#ifdef __cplusplus
}
#endif
#endif
