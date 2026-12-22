/* cdwait.h on the host (test_cdread, test_satboot): registers are fakecd.c's CD block and VDP2 field clock. */
#include <stdint.h>
uint16_t host_hirq(void);
void host_hirq_w(uint16_t v);
uint16_t host_cr(int n);
void host_cr_w(int n, uint16_t v);
uint32_t host_data(void);
uint16_t host_tvstat(void);
void host_turn(void);

#define HIRQ_R()   host_hirq()
#define HIRQ_W(v)  host_hirq_w((uint16_t)(v))
#define CR_R(n)    host_cr(n)
#define CR_W(n, v) host_cr_w((n), (uint16_t)(v))
#define DATA_R()   host_data()
#define TVSTAT_R() host_tvstat()
#define SETTLE_TURN() host_turn()
void host_data_w(uint32_t v);
#define DATA_W(v)  host_data_w((uint32_t)(v))
