/* What a backend that has just started writes when the interface tells its mix, through the
 * actual handleregs and handleosc. The helpers and sinks are those of mix_phase.c. */
#define main unused_phase_probe_main
#include "mix_phase.c"
#undef main

enum { DB_0 = 0, DB_MINUS_6 = -60 & 0x7fff, DB_FLOOR = -650 & 0x7fff, PAN_MID = 0x8000 };

static unsigned mixreg(int in,int out)
{
    return 0x2000u|(unsigned)out<<6|(unsigned)in;
}
static void link_outputs(int left)
{
    struct param p={.in=-1,.out=left};
    report((unsigned)ffucxii.ctltoreg(OUTPUT_STEREO,&p),1);
}
/* A UCX II that was switched off and on reports its mix and is silent: its coefficients are
 * gone until somebody writes them (measured 2026-12-31). So the first read has to. */
static void a_first_read_writes_the_mix(void)
{
    initialize();
    link_outputs(2);
    report(mixreg(1,2),DB_0);report(mixreg(1,2),PAN_MID);
    report(mixreg(5,4),DB_MINUS_6);report(mixreg(5,4),PAN_MID);
    assert(written(cell(1,2))==0x8b50 && written(cell(1,3))==0x8b50);
    assert(written(cell(5,4))==0x8804);
    ++cases;
    words=0;
    report(mixreg(6,4),DB_FLOOR);report(mixreg(6,4),PAN_MID);
    assert(words==0);                                          /* a silent cell needs nothing */
    ++cases;
}
/* A mute sent before the cell is known has no coefficient to silence yet. */
static void a_mute_before_the_first_read(void)
{
    initialize();
    osc("/input/2/mute",",i",0,1);
    words=0;
    report(mixreg(1,2),DB_0);report(mixreg(1,2),PAN_MID);
    assert(written(cell(1,2))==0 && written(cell(0,2))==~0u);
    for(unsigned i=0;i<words;i++)assert(vals[i]==0);           /* never audible in between */
    ++cases;
    words=0;
    osc("/input/2/mute",",i",0,0);
    assert(written(cell(1,2))==0x9000);
    ++cases;
}
static void a_linked_output_is_silent_on_both_sides(void)
{
    initialize();
    link_outputs(2);
    osc("/input/2/mute",",i",0,1);
    words=0;
    report(mixreg(1,2),DB_0);report(mixreg(1,2),PAN_MID);
    assert(written(cell(1,2))==0 && written(cell(1,3))==0);
    words=0;
    osc("/input/2/mute",",i",0,0);
    assert(written(cell(1,2))==0x8b50 && written(cell(1,3))==0x8b50);
    ++cases;
}
/* The interface's own report of a mute works the same way, and once the cell is known a
 * second read costs nothing. */
static void a_reported_mute(void)
{
    initialize();
    report(1u<<6,1);
    report(mixreg(1,2),DB_0);report(mixreg(1,2),PAN_MID);
    assert(inputs[1].mute && written(cell(1,2))==0);
    words=0;
    report(1u<<6,1);
    report(mixreg(1,2),DB_0);report(mixreg(1,2),PAN_MID);
    assert(words==0);
    ++cases;
}
int main(void)
{
    a_first_read_writes_the_mix();
    a_mute_before_the_first_read();
    a_linked_output_is_silent_on_both_sides();
    a_reported_mute();
    printf("PASS actual_after_start_cases=%u\n",cases);
    return 0;
}
