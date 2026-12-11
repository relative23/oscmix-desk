/* The recorder's commands through the actual handleosc (patch 0022).
 * Play, stop, record and delete had no register in the node table: the backend
 * took them and wrote nothing. They now end as the command words of register
 * 0x3E9A and the delete word of 0x3E9B. Stop is the plain word where the device
 * has reported a state other than recording, and the word that ends a recording
 * at once otherwise. A recording is stamped by the device's own clock, which
 * only the host sets, so record writes the host's local time and date first.
 * Delete names a file of the list the device has reported, or writes nothing.
 * And a refresh tells a client that the commands reach the device, which it
 * cannot see otherwise: a backend without them takes a command and is silent.
 * Only the OSC and MIDI sinks and the clock are substituted. */
#define _XOPEN_SOURCE 700
#include <stdlib.h>
#include <time.h>
static time_t probe_now;
static time_t probe_time(time_t *out)
{
    if (out) *out = probe_now;
    return probe_now;
}
#define time(out) probe_time(out)
#include "oscmix.c"
extern const struct device ffucxii;
static struct input input_store[40];
static struct output output_store[20];
static float matrix[20][40];
static unsigned char observed[20][20];
static int cases;
static unsigned char midi[4096];
static unsigned char spoken[8192];
static size_t midilen, said;
static bool speaks;

void writeosc(const void *ptr, size_t len)
{
    assert(said + len <= sizeof spoken);
    memcpy(spoken + said, ptr, len);
    said += len;
}
void writemidi(const void *ptr, size_t len)
{
    assert(midilen + len <= sizeof midi);
    memcpy(midi + midilen, ptr, len);
    midilen += len;
}
void oscsource(unsigned value) { (void)value; }

/* The UCX II, or a device like it that lacks the registers of up to two controls. */
static struct device some;
static enum control lacking[2] = {NUMCTLS, NUMCTLS};
static int some_ctltoreg(enum control ctl, const struct param *p)
{
    if (ctl == lacking[0] || ctl == lacking[1]) return -1;
    return ffucxii.ctltoreg(ctl, p);
}
static void lacks(enum control first, enum control second)
{
    lacking[0] = first;
    lacking[1] = second;
}
static void start(void)
{
    memset(nodeindex, 0xFF, sizeof nodeindex);
    maptree(roottree, 0);
    some = ffucxii;
    some.ctltoreg = some_ctltoreg;
    inputs = input_store; outputs = output_store; device = &some;
    for (int o = 0; o < 20; o++) { outputs[o].mix = matrix[o]; outputs[o].mix_observed = observed[o]; }
    for (int i = 0; i < 40; i++) inputs[i].width = 100;
}
static void report(unsigned reg, unsigned value)
{
    uint_least32_t word = (uint_least32_t)reg << 16 | value;
    handleregs(&word, 1);
    oscflush();
}
/* One command as a client sends it: the address, and an integer where ``types`` names one. */
static int command(const char *addr, const char *types, int value)
{
    unsigned char raw[64];
    struct oscmsg msg = {.buf = raw, .end = raw + sizeof raw};
    oscputstr(&msg, addr);
    oscputstr(&msg, types);
    if (types[1] == 'i') oscputint(&msg, value);
    midilen = 0;
    said = 0;
    return handleosc(raw, (size_t)(msg.buf - raw));
}
/* The words written since the command, decoded apart from the backend's encoder: one
 * packet a word, five groups of seven bits, lowest first, the whole of odd parity. */
static void wrote(size_t count, ...)
{
    va_list ap;
    size_t at = 0, found = 0;
    va_start(ap, count);
    while (at < midilen) {
        assert(midilen - at == 12 || midilen - at >= 24);
        assert(memcmp(midi + at, "\xF0\x00\x20\x0D\x10\x00", 6) == 0 && midi[at + 11] == 0xF7);
        uint32_t word = 0;
        int ones = 0;
        for (int k = 0; k < 5; k++) {
            assert(midi[at + 6 + k] < 0x80);
            word |= (uint32_t)midi[at + 6 + k] << (7 * k);
        }
        for (uint32_t rest = word; rest; rest >>= 1) ones += (int)(rest & 1);
        assert(ones % 2 == 1);
        unsigned reg = word >> 16 & 0x7FFF, value = word & 0xFFFF;
        if (found >= count) {
            fprintf(stderr, "case %d: a word too many, %04X = %04X\n", cases, reg, value);
            abort();
        }
        unsigned wantreg = va_arg(ap, unsigned), wantvalue = va_arg(ap, unsigned);
        if (reg != wantreg || value != wantvalue) {
            fprintf(stderr, "case %d: wrote %04X = %04X, wanted %04X = %04X\n", cases, reg, value,
                    wantreg, wantvalue);
            abort();
        }
        ++found;
        at += 12;
    }
    va_end(ap);
    if (found != count) {
        fprintf(stderr, "case %d: wrote %zu words, wanted %zu\n", cases, found, count);
        abort();
    }
    /* a command is no report: nothing is said to the clients */
    assert(speaks || said == 0);
    ++cases;
}
enum { STATUS = 0x3580, NUMFILES = 0x3586, CONTROL = 0x3E9A, DELETE = 0x3E9B, SELECT = 0x3E9C,
       CLOCK = 0x3E08, DATE = 0x3E09 };

/* Play and stop, and stop by what the device has said of its state. */
static void transport(void)
{
    assert(command("/durec/play", ",", 0) == 0);
    wrote(1, CONTROL, 0x8123u);
    /* nothing reported yet: the word that also ends a recording */
    assert(command("/durec/stop", ",", 0) == 0);
    wrote(1, CONTROL, 0x8120u);
    static const struct { unsigned status, word; } stops[] = {
        {0x0000, 0x8121}, {0x0020, 0x8121},  /* no medium, and as the user's interface says it */
        {0x0005, 0x8121}, {0x2D0A, 0x8121}, {0x000B, 0x8121},  /* stopped, playing, paused */
        {0x0006, 0x8120}, {0x4106, 0x8120},  /* recording */
        {0x0005, 0x8121},  /* and stopped again */
    };
    for (size_t i = 0; i < LEN(stops); i++) {
        report(STATUS, stops[i].status);
        assert(command("/durec/stop", ",", 0) == 0);
        wrote(1, CONTROL, stops[i].word);
    }
    /* a command takes no argument: with one it writes nothing */
    command("/durec/play", ",i", 1);
    wrote(0);
    command("/durec/stop", ",i", 1);
    wrote(0);
    command("/durec/record", ",i", 1);
    wrote(0);
}
/* Record sets the device's clock to the host's local time, then starts. */
static void record(void)
{
    static const struct { time_t now; unsigned clock, date; } stamps[] = {
        {1793799420, 0x0E25, 0x3564},  /* 2026-11-04 13:37:00 UTC: 14:37 one hour east */
        {946681199, 0x173B, 0xC79F},   /* 1999-12-31 22:59:59 UTC: 23:59 on the 31st */
        {1798759800, 0x001E, 0x3621},  /* 2026-12-31 23:30:00 UTC: 0:30 on 2027-01-01 */
    };
    for (size_t i = 0; i < LEN(stamps); i++) {
        probe_now = stamps[i].now;
        assert(command("/durec/record", ",", 0) == 0);
        wrote(3, CLOCK, stamps[i].clock, DATE, stamps[i].date, CONTROL, 0x8122u);
    }
    /* a host that cannot tell the time still records */
    probe_now = (time_t)-1;
    assert(command("/durec/record", ",", 0) == 0);
    wrote(1, CONTROL, 0x8122u);
    /* and so does a device without one of the clock's two registers: no half a clock */
    probe_now = stamps[0].now;
    lacks(RTC_TIME, NUMCTLS);
    assert(command("/durec/record", ",", 0) == 0);
    wrote(1, CONTROL, 0x8122u);
    lacks(RTC_DATE, NUMCTLS);
    assert(command("/durec/record", ",", 0) == 0);
    wrote(1, CONTROL, 0x8122u);
    lacks(NUMCTLS, NUMCTLS);
}
/* Delete and select name a file by its place; delete only a file of the reported list. */
static void files(void)
{
    command("/durec/delete", ",i", 0);
    wrote(0);
    report(NUMFILES, 3);
    assert(command("/durec/delete", ",i", 2) == 0);
    wrote(1, DELETE, 0x8002u);
    assert(command("/durec/delete", ",i", 0) == 0);
    wrote(1, DELETE, 0x8000u);
    command("/durec/delete", ",i", 3);
    wrote(0);
    command("/durec/delete", ",i", -1);
    wrote(0);
    command("/durec/delete", ",i", 0x8000);
    wrote(0);
    command("/durec/delete", ",", 0);
    wrote(0);
    assert(command("/durec/file", ",i", 1) == 0);
    wrote(1, SELECT, 0x8001u);
    report(NUMFILES, 0);
    command("/durec/delete", ",i", 0);
    wrote(0);
}
/* A refresh writes its one word and says the commands reach the device, ``times`` times. */
static void announces(size_t times)
{
    static const unsigned char word[] = "/durec/commands\0,i\0\0\0\0\0\1";  /* and one NUL more */
    size_t at, found = 0;

    speaks = true;
    assert(command("/refresh", ",", 0) == 0);
    oscflush();
    for (at = 0; at + sizeof word - 1 <= said; at++)
        found += memcmp(spoken + at, word, sizeof word - 1) == 0;
    if (found != times) {
        fprintf(stderr, "case %d: the commands were announced %zu times\n", cases, found);
        abort();
    }
    wrote(1, 0x3E04u, 0x67CDu);
    speaks = false;
}
/* Only a device with a register for the commands and one for delete is said to take them. */
static void announced(void)
{
    announces(1);
    lacks(DUREC_DELETE, NUMCTLS);
    announces(0);
    lacks(DUREC_CONTROL, NUMCTLS);
    announces(0);
    lacks(NUMCTLS, NUMCTLS);
    announces(1);
}
int main(void)
{
    setenv("TZ", "PRB-1", 1);
    tzset();
    start();
    transport();
    record();
    files();
    announced();
    printf("PASS actual_durec_command_cases=%d\n", cases);
    return 0;
}
