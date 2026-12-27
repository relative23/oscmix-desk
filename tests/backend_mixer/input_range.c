/* Addresses past the inputs and the range of the input gain (patch 0023), through the actual
 * handleosc. The helpers and sinks are those of mix_phase.c. */
#define main unused_phase_probe_main
#include "mix_phase.c"
#undef main

static int send(const char *path,const char *type,float f,int i)
{
    unsigned char raw[256];
    struct oscmsg msg={.buf=raw,.end=raw+sizeof raw,.type=NULL};
    oscputstr(&msg,path);oscputstr(&msg,type);
    if(type[1]=='f')oscputfloat(&msg,f);else oscputint(&msg,i);
    assert(!msg.err);words=0;
    return handleosc(raw,msg.buf-raw);
}
/* An address names one of the 20 inputs or nothing. */
static void past_the_inputs(void)
{
    static const char *const paths[]={"/input/21/phase","/input/40/phase","/input/21/stereo",
        "/input/30/playchan","/input/40/msproc","/input/21/mute","/input/21/reflevel",
        "/input/0/phase","/input/41/phase"};
    initialize();
    for(unsigned i=0;i<sizeof paths/sizeof *paths;i++){
        assert(send(paths[i],",i",0,1)==0 && words==0);
        ++cases;
    }
    assert(send("/input/25/gain",",f",10,0)==0 && words==0);
    for(int i=0;i<40;i++)assert(!inputs[i].phase && !inputs[i].mute && !inputs[i].stereo);
    ++cases;
    assert(send("/input/20/phase",",i",0,1)==0 && words==1 && regs[0]==0x04C7 && vals[0]==1);
    assert(send("/playback/20/mute",",i",0,1)==0 && inputs[39].mute);
    ++cases;
}
static void gain_range(void)
{
    static const struct {const char *path;float db;unsigned reg,value;} sent[]={
        {"/input/1/gain",12.3f,0x0008,123},{"/input/1/gain",75,0x0008,750},
        {"/input/1/gain",500,0x0008,750},{"/input/1/gain",1e30f,0x0008,750},
        {"/input/2/gain",-5,0x0048,0},{"/input/3/gain",24,0x0088,240},
        {"/input/3/gain",24.1f,0x0088,240},{"/input/5/gain",75,0x0108,240},
        {"/input/8/gain",0.1f,0x01C8,1},
        {"/input/1/gain",10.16f,0x0008,101},                /* cut to a tenth as before */
    };
    initialize();
    for(unsigned i=0;i<sizeof sent/sizeof *sent;i++){
        assert(send(sent[i].path,",f",sent[i].db,0)==0);
        assert(words==1 && regs[0]==sent[i].reg && vals[0]==sent[i].value);
        ++cases;
    }
    assert(send("/input/9/gain",",f",10,0)==0 && words==0);    /* an input without a gain */
    ++cases;
    assert(send("/input/1/gain",",f",NAN,0)==-1 && words==0);
    assert(send("/input/1/gain",",f",INFINITY,0)==-1 && words==0);
    ++cases;
}
int main(void)
{
    past_the_inputs();gain_range();
    printf("PASS actual_input_range_cases=%u\n",cases);
    return 0;
}
