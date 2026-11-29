/* The apps' side of BoostDeck's frame (src/gauge_core.c), which the plugins use. */
#include "gauge_core.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
static int parse_field(unsigned field, const char *replacement, bd_frame *out) {
    const char *tokens[]={"NBG2","1","0","31","1","18","0","14.7","0","-5","0","40","0","90","0"};
    char packet[BD_MAX_PACKET];
    size_t used=0;
    unsigned i;
    assert(field < sizeof tokens / sizeof tokens[0]);
    tokens[field]=replacement;
    for (i=0;i<sizeof tokens / sizeof tokens[0];++i) {
        int n=snprintf(packet+used,sizeof packet-used,"%s%s",i ? " " : "",tokens[i]);
        assert(n>0 && (size_t)n<sizeof packet-used);
        used+=(size_t)n;
    }
    return bd_parse(packet,used,out);
}
static void test_parser_boundaries(void) {
    const unsigned unsigned_fields[]={1,2,3,4,6,8,10,12,14};
    const char *bad_unsigned[]={"-1","+1","-4294967296","18446744073709551616","99999999999999999999999999999999999","1x",""};
    bd_frame out;
    unsigned i,j;
    for (i=0;i<sizeof unsigned_fields / sizeof unsigned_fields[0];++i)
        for (j=0;j<sizeof bad_unsigned / sizeof bad_unsigned[0];++j)
            assert(!parse_field(unsigned_fields[i],bad_unsigned[j],&out));
    assert(!parse_field(2,"-4294967296",&out));
    assert(!parse_field(3,"-4294967265",&out));
    assert(!parse_field(3,"4294967327",&out));
    assert(parse_field(1,"4294967295",&out) && out.seq==UINT32_MAX);
    assert(!parse_field(1,"4294967296",&out));
    assert(parse_field(2,"1",&out) && out.demo==1);
    assert(!parse_field(2,"2",&out));
    assert(parse_field(3,"31",&out) && out.valid==31);
    assert(!parse_field(3,"32",&out));
    assert(parse_field(4,"18446744073709551615",&out) && out.sent_ms==UINT64_MAX);
    for (i=6;i<=14;i+=2) {
        assert(parse_field(i,"999999",&out));
        assert(!parse_field(i,"1000000",&out));
    }
    assert(parse_field(1,"\t 123\r\n",&out) && out.seq==123);
    assert(!parse_field(1,"1 2",&out));
    assert(!parse_field(5,"inf",&out));
    assert(!parse_field(5,"1e999",&out));
    assert(!parse_field(5,"10000.1",&out));
    assert(parse_field(5,"-10000",&out) && out.value[0]==-10000);
    { const char embedded_nul[]="NBG2 1 0 31 1 18 0 14 0 0 0 40 0 90 0\0junk";
      assert(!bd_parse(embedded_nul,sizeof embedded_nul-1,&out)); }
}
int main(void) {
    /* A frame as rust/boostdeck-collector sends it (rust/ena-diag/src/gauge.rs). */
    const char sent[]="NBG3 123 0 31 1234567890123 18.250000 0 14.700000 0 -5.000000 0 49.500000 0 94.000000 0"
                      " 0.000000 0 0.000000 0 0.000000 0\n";
    bd_frame g;
    char packet[BD_MAX_PACKET];
    size_t n=sizeof sent-1;
    test_parser_boundaries();
    memset(packet,' ',sizeof packet);
    memcpy(packet,sent,n);
    assert(bd_parse(packet,n,&g));
    assert(g.seq==123 && g.valid==31 && fabs(g.value[0]-18.25)<.0001);
    assert(g.sent_ms==1234567890123ULL);
    assert(bd_is_fresh(&g,0,2499)); assert(!bd_is_fresh(&g,0,2500));
    assert(bd_is_fresh(&g,BD_IAT,3499)); assert(!bd_is_fresh(&g,BD_IAT,3500));
    g.age_ms[0]=2000; assert(bd_is_fresh(&g,0,499)); assert(!bd_is_fresh(&g,0,500));
    g.valid=0; assert(!bd_is_fresh(&g,0,0)); assert(!bd_is_fresh(&g,9,0));
    assert(!bd_parse("NBG2",4,&g)); assert(!bd_parse(packet,BD_MAX_PACKET,&g));
    { const char *bad="NBG2 1 0 31 1 nan 0 14 0 0 0 40 0 90 0";
      assert(!bd_parse(bad,strlen(bad),&g)); }
    packet[n-1]='x'; assert(!bd_parse(packet,n,&g));
    assert(fabs(bd_display_value(BD_BOOST,14.5037738,1)-1)<.0001);
    assert(fabs(bd_display_value(BD_IAT,100,0)-212)<.0001);
    assert(fabs(bd_display_value(BD_OIL,1,0)-14.5037738)<.0001);
    puts("Core: the frame parser, its limits, stale data and display units passed.");
    return 0;
}
