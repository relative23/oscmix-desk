/* The recorder's state at a refresh, through the actual handleregs and handleosc.
 * The UCX II reports a DURec register when it changes, and the handlers pass on
 * what differs from the backend's cache. Before this patch the cache began at
 * zero and a refresh said nothing of the recorder: a first report of zero (no
 * medium, no file, no error) reached no client, and a client that connected
 * later learned nothing at all. Now the cache begins unknown, every first report
 * is passed on, and a refresh says again what the device has reported, the file
 * list in bounded parts and to a bound. A refresh writes to the device what it
 * wrote before. Since patch 0022 it says first that the backend can command the
 * recorder, which the cases here expect.
 * Only the OSC and MIDI sinks are substituted. */
#include "oscmix.c"
extern const struct device ffucxii;
static struct input input_store[40];
static struct output output_store[20];
static float matrix[20][40];
static unsigned char observed[20][20];
static int cases;

/* What the backend said since the last clear: every message as one line of text. */
static char said[400000];
static size_t saidlen, deliveries, largest, bytes;
static unsigned char midi[4096];
static size_t midilen;

static uint32_t be32(const unsigned char *p)
{
    return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
}
static size_t padded(const unsigned char *s) { return (strlen((const char *)s) + 4) & ~(size_t)3; }
void writeosc(const void *ptr, size_t len)
{
    const unsigned char *p = ptr, *end = p + len;
    assert(len >= 16 && memcmp(p, "#bundle", 8) == 0);
    ++deliveries;
    bytes += len;
    if (len > largest) largest = len;
    for (p += 16; p < end;) {
        uint32_t size = be32(p);
        const unsigned char *msg = p + 4, *type = msg + padded(msg), *arg = type + padded(type);
        assert(msg + size <= end && type[0] == ',');
        saidlen += (size_t)snprintf(said + saidlen, sizeof said - saidlen, "%s", (const char *)msg);
        for (const unsigned char *t = type + 1; *t; ++t) {
            assert(saidlen < sizeof said - 64);
            if (*t == 'i') {
                saidlen += (size_t)snprintf(said + saidlen, sizeof said - saidlen, " %d", (int)be32(arg));
                arg += 4;
            } else if (*t == 'f') {
                uint32_t bits = be32(arg);
                float value;
                memcpy(&value, &bits, sizeof value);
                saidlen += (size_t)snprintf(said + saidlen, sizeof said - saidlen, " %.4f", (double)value);
                arg += 4;
            } else {
                assert(*t == 's');
                saidlen += (size_t)snprintf(said + saidlen, sizeof said - saidlen, " \"%s\"", (const char *)arg);
                arg += padded(arg);
            }
        }
        assert(arg == msg + size);
        said[saidlen++] = '\n';
        said[saidlen] = 0;
        p = msg + size;
    }
}
void writemidi(const void *ptr, size_t len)
{
    assert(midilen + len <= sizeof midi);
    memcpy(midi + midilen, ptr, len);
    midilen += len;
}
void oscsource(unsigned value) { (void)value; }

static void clear(void)
{
    saidlen = 0; said[0] = 0; deliveries = 0; largest = 0; bytes = 0; midilen = 0;
}
/* The backend as the program starts it: the recorder's cache is left as it is. */
static void start(void)
{
    memset(nodeindex, 0xFF, sizeof nodeindex);
    maptree(roottree, 0);
    inputs = input_store; outputs = output_store; device = &ffucxii;
    for (int o = 0; o < 20; o++) { outputs[o].mix = matrix[o]; outputs[o].mix_observed = observed[o]; }
    for (int i = 0; i < 40; i++) inputs[i].width = 100;
    clear();
}
/* A recorder nothing is known of, for the cases after the first. */
static void forget(void)
{
    free(durec.files);
    durec.files = NULL; durec.fileslen = 0; durec.counted = false;
    durec.status = durec.position = durec.time = durec.usberrors = durec.usbload = INT_MIN;
    durec.file = durec.recordtime = durec.next = durec.playmode = INT_MIN;
    durec.totalspace = durec.freespace = NAN;
    durec.index = -1;
    clear();
}
static void report(unsigned reg, unsigned value)
{
    uint_least32_t word = (uint_least32_t)reg << 16 | value;
    handleregs(&word, 1);
    oscflush();
}
/* A refresh writes one word to the device, register 0x3E04 = 0x67CD with its parity bit
 * (0xBE0467CD in five groups of seven bits, lowest first), and nothing else. */
static const unsigned char REFRESH_WORD[] = {
    0xF0, 0x00, 0x20, 0x0D, 0x10, 0x00, 0x4D, 0x4F, 0x11, 0x70, 0x0B, 0xF7,
};
static void refresh(void)
{
    unsigned char raw[32];
    struct oscmsg msg = {.buf = raw, .end = raw + sizeof raw};
    oscputstr(&msg, "/refresh");
    oscputstr(&msg, ",");
    clear();
    assert(handleosc(raw, (size_t)(msg.buf - raw)) == 0);
    assert(midilen == sizeof REFRESH_WORD && memcmp(midi, REFRESH_WORD, midilen) == 0);
}
/* The lines said that begin with ``prefix``, as one text. */
static const char *lines(const char *prefix)
{
    static char found[400000];
    size_t used = 0, n = strlen(prefix);
    for (const char *line = said; *line;) {
        const char *next = strchr(line, '\n') + 1;
        if (strncmp(line, prefix, n) == 0) {
            memcpy(found + used, line, (size_t)(next - line));
            used += (size_t)(next - line);
        }
        line = next;
    }
    found[used] = 0;
    return found;
}
static void expect(const char *prefix, const char *want)
{
    const char *got = lines(prefix);
    if (strcmp(got, want) != 0) {
        fprintf(stderr, "case %d, %s: said\n%swanted\n%s", cases, prefix, got, want);
        abort();
    }
    ++cases;
}
enum {
    STATUS = 0x3580, TIME, UNUSED, USBLOAD, TOTALSPACE, FREESPACE, NUMFILES, FILENUMBER, NEXT,
    RECORDTIME, INDEX, NAME0, NAME1, NAME2, NAME3, INFO, LENGTH,
};
static void describe(unsigned index, const char *name, unsigned info, unsigned length)
{
    report(INDEX, index);
    for (unsigned k = 0; k < 4; k++)
        report(NAME0 + k, (unsigned)(unsigned char)name[2 * k] | (unsigned)(unsigned char)name[2 * k + 1] << 8);
    report(INFO, info);
    report(LENGTH, length);
}
/* Nothing reported since the start: a refresh says of the recorder only that this backend
 * can command it. */
static void nothing_known(void)
{
    start();
    refresh();
    expect("/durec/", "/durec/commands 1\n");
    assert(strncmp(lines("/playback/"), "/playback/1/stereo 0\n/playback/2/stereo 0\n", 42) == 0);
    assert(deliveries == 1);
}
/* A first report since the start is news, also of zero; the same again is not. */
static void first_reports(void)
{
    clear();  /* what the refresh before said of the commands */
    report(STATUS, 0x0020);  /* the user's interface without a medium */
    expect("/durec/", "/durec/status 0 \"No Media\"\n/durec/position 0\n");
    clear(); report(STATUS, 0x0020); expect("/durec/", "");
    clear(); report(TIME, 0); expect("/durec/", "/durec/time 0\n");
    clear(); report(TIME, 0); expect("/durec/", "");
    clear(); report(USBLOAD, 0); expect("/durec/", "/durec/usbload 0\n/durec/usberrors 0\n");
    clear(); report(TOTALSPACE, 0); expect("/durec/", "/durec/totalspace 0.0000\n");
    clear(); report(FREESPACE, 0); expect("/durec/", "/durec/freespace 0.0000\n");
    clear(); report(FREESPACE, 0); expect("/durec/", "");
    clear(); report(NUMFILES, 0); expect("/durec/", "/durec/numfiles 0\n");
    clear(); report(NUMFILES, 0); expect("/durec/", "");
    clear(); report(FILENUMBER, 0); expect("/durec/", "/durec/file 0\n");
    clear(); report(FILENUMBER, 0); expect("/durec/", "");
    clear(); report(NEXT, 0); expect("/durec/", "/durec/next 0\n/durec/playmode 0 \"Single\"\n");
    clear(); report(NEXT, 0); expect("/durec/", "");
    clear(); report(RECORDTIME, 0); expect("/durec/", "/durec/recordtime 0\n");
    clear(); report(RECORDTIME, 0); expect("/durec/", "");
    /* and a refresh says all of it again, once */
    refresh();
    expect("/durec/",
           "/durec/commands 1\n"
           "/durec/status 0 \"No Media\"\n/durec/position 0\n/durec/time 0\n/durec/usbload 0\n"
           "/durec/usberrors 0\n/durec/totalspace 0.0000\n/durec/freespace 0.0000\n/durec/numfiles 0\n"
           "/durec/file 0\n/durec/next 0\n/durec/playmode 0 \"Single\"\n/durec/recordtime 0\n");
    assert(deliveries == 1);
    ++cases;
}
/* What was reported is said again with its values; what was not is left out. */
static void a_medium_with_files(void)
{
    forget();
    report(STATUS, 0x2D0A);      /* playing, 45 of 65 along */
    report(TIME, 754);
    report(USBLOAD, 0x1F02);     /* load 31 %, two errors */
    report(TOTALSPACE, 0x7D90);  /* 2009 GB, as the user's interface reported */
    report(FREESPACE, 0x22F0);   /* 559 GB */
    report(NUMFILES, 4);
    report(FILENUMBER, 2);
    report(NEXT, 0x5001);        /* next file 1, play mode 5 */
    describe(0, "TAKE0001", 0x0202, 61);   /* 48 kHz, two channels */
    describe(2, "LIVE\0\0\0\0", 0x1405, 3600);  /* 96 kHz, twenty channels */
    report(INDEX, 3);            /* a length alone describes an entry too */
    report(LENGTH, 12);
    refresh();
    expect("/durec/",
           "/durec/commands 1\n"
           "/durec/status 10 \"Playing\"\n/durec/position 69\n/durec/time 754\n/durec/usbload 31\n"
           "/durec/usberrors 2\n/durec/totalspace 2009.0000\n/durec/freespace 559.0000\n"
           "/durec/numfiles 4\n/durec/file 2\n/durec/next 1\n/durec/playmode 5 \"Repeat All\"\n"
           "/durec/name 0 \"TAKE0001\"\n/durec/samplerate 0 48000\n/durec/channels 0 2\n"
           "/durec/length 0 61\n"
           "/durec/name 2 \"LIVE\"\n/durec/samplerate 2 96000\n/durec/channels 2 20\n"
           "/durec/length 2 3600\n"
           "/durec/name 3 \"\"\n/durec/samplerate 3 0\n/durec/channels 3 0\n/durec/length 3 12\n");
    /* the record time was never reported, and the entry 1 never described */
    assert(!strstr(said, "/durec/recordtime") && !strstr(said, "/durec/name 1 "));
    /* the scalars with the playback flags, then the files */
    assert(deliveries == 2);
    ++cases;
    /* a list an index grew, without a count, has its length said too */
    forget();
    describe(1, "ONLY\0\0\0\0", 0x0101, 9);
    refresh();
    expect("/durec/",
           "/durec/commands 1\n"
           "/durec/numfiles 2\n/durec/name 1 \"ONLY\"\n/durec/samplerate 1 44100\n/durec/channels 1 1\n"
           "/durec/length 1 9\n");
    /* an unnamed status says its number alone */
    forget();
    report(STATUS, 0x0007);
    refresh();
    expect("/durec/status", "/durec/status 7\n");
}
/* The names said, in the order of the list, each as the probe gave it. */
static size_t names_said(void)
{
    char want[64];
    size_t names = 0;
    for (const char *line = lines("/durec/name "); *line; line = strchr(line, '\n') + 1) {
        snprintf(want, sizeof want, "/durec/name %zu \"F%07zu\"\n", names, names);
        assert(strncmp(line, want, strlen(want)) == 0);
        ++names;
    }
    return names;
}
/* A list of 1050 files is said whole, in deliveries of bounded size that a client's queue
 * (1024 packets, 256 KiB with 24 bytes of header each) takes at once; of a longer list a
 * refresh says the count and the first 1050 files. */
static void the_longest_list(void)
{
    enum { FILES = 1050 };
    char name[9], want[64];
    /* the bound counts the files said, not their place in the list */
    forget();
    report(NUMFILES, FILES + 2);
    describe(FILES + 1, "FAR\0\0\0\0\0", 0x0202, 3);
    refresh();
    expect("/durec/name", "/durec/name 1051 \"FAR\"\n");
    forget();
    report(NUMFILES, FILES);
    for (unsigned i = 0; i < FILES; i++) {
        snprintf(name, sizeof name, "F%07u", i);
        describe(i, name, 0x0202, i + 1);
    }
    refresh();
    assert(names_said() == FILES);
    snprintf(want, sizeof want, "/durec/length %d %d\n", FILES - 1, FILES);
    assert(strstr(said, want));
    /* sixteen files a delivery after the first, none near the 8192 bytes one can carry */
    assert(deliveries == 67);
    assert(largest <= 2400);
    assert(bytes + deliveries * 24 <= 150000);
    ++cases;
    report(NUMFILES, FILES + 2);
    for (unsigned i = FILES; i < FILES + 2; i++) {
        snprintf(name, sizeof name, "F%07u", i);
        describe(i, name, 0x0202, i + 1);
    }
    refresh();
    expect("/durec/numfiles", "/durec/numfiles 1052\n");
    assert(names_said() == FILES);
    assert(!strstr(said, "/durec/name 1050 ") && !strstr(said, "/durec/length 1050 "));
    assert(deliveries == 67);
    ++cases;
}
int main(void)
{
    nothing_known();
    first_reports();
    a_medium_with_files();
    the_longest_list();
    printf("PASS actual_durec_refresh_cases=%d\n", cases);
    return 0;
}
