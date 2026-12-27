/* Viper 8K (0091, v1.03.01_r1, PAW3399, Cortex-M4) combined 0B:86 livehook + replay.
 * Compacted into INIT cave (0x2000EA50..0x2000EC72, 546 B).
 * Link with --defsym=STOCK_0B_HANDLER=0x2000D639 --defsym=STOCK_SPI_READ=0x2000F105 --defsym=STOCK_SPI_WRITE=0x2000F195.
 * Offline Unicorn simulation only. No hardware/flashing claims.
 */
#include <stdint.h>

#define PKT_BUF          ((volatile uint8_t *)0x04003038u)
#define PERSIST_RAM_BASE ((volatile uint32_t *)0x04005800u)
#define PERSIST_MAGIC1   0x56384B31u /* "V8K1" */
#define PERSIST_MAX      16u

extern void STOCK_0B_HANDLER(void);
extern uint32_t STOCK_SPI_READ(uint32_t reg, uint8_t *out_val);
extern uint32_t STOCK_SPI_WRITE(uint32_t reg, uint32_t val);

__attribute__((noinline))
static uint32_t persist_ctl(volatile uint32_t *ram, uint32_t set_cnt) {
    uint32_t m1 = PERSIST_MAGIC1;
    if (set_cnt <= PERSIST_MAX) {
        ram[2] = set_cnt;
        __asm__ volatile("" ::: "memory");
        ram[0] = m1;
        ram[1] = ~m1;
        return 0u;
    }
    return (ram[0] == m1 && ram[1] == ~m1 && ram[2] <= PERSIST_MAX) ? ram[2] : 0u;
}

__attribute__((noinline))
static int spi_op(uint32_t entry, uint32_t mode) {
    /* mode: 0=write+readback, 1=read, 2=replay(0D:48 bit0 RMW). Returns 0..255 or -1. */
    uint32_t bank = entry >> 16, reg = (entry >> 8) & 0xFFu, val = entry & 0xFFu;
    uint8_t cur = 0u;
    int res = -1;
    if (bank) STOCK_SPI_WRITE(0x7Fu, bank);
    if (mode != 1u) {
        if (mode == 2u && (entry >> 8) == 0x0D48u) {
            if (!STOCK_SPI_READ(reg, &cur)) goto out;
            val = (cur & 0xFEu) | (val & 1u);
        }
        STOCK_SPI_WRITE(reg, val);
    }
    if (mode == 2u) res = (int)val;
    else if (STOCK_SPI_READ(reg, &cur)) res = cur;
out:
    if (bank) STOCK_SPI_WRITE(0x7Fu, 0u);
    return res;
}

__attribute__((section(".text.overlay")))
void overlay(void) {
    volatile uint8_t *pkt = PKT_BUF;
    if (((uint32_t)pkt[6] | ((uint32_t)pkt[7] << 8)) != 0x860Bu) {
        STOCK_0B_HANDLER();
        return;
    }

    uint32_t w = *(volatile uint32_t *)(pkt + 8);
    uint32_t op = w & 0xFFu, bank = (w >> 8) & 0xFFu, reg = (w >> 16) & 0xFFu, val = w >> 24;
    if (pkt[5] != 4u || op < 1u || op > 4u) goto bad;

    volatile uint32_t *ram = PERSIST_RAM_BASE;
    uint32_t cnt = persist_ctl(ram, 0xFFu);
    if (op >= 3u) {
        if (op == 3u) { persist_ctl(ram, 0u); cnt = 0u; }
        *(volatile uint32_t *)(pkt + 8) = 0xAAu | (cnt << 24);
        return;
    }

    if (bank > 0x18u || reg >= 0x7Fu || (op == 2u && val)) goto bad;

    uint32_t key = (bank << 16) | (reg << 8);
    uint32_t slot = cnt;
    uint8_t err;
    if (op == 1u) {
        for (uint32_t i = 0u; i < cnt; i++) {
            if ((ram[3u + i] & 0xFFFF00u) == key) { slot = i; break; }
        }
        if (slot >= PERSIST_MAX) { err = 0xEEu; goto fail3; }
    }
    int r = spi_op(key | val, op - 1u);
    if (r < 0) { err = 0xBBu; goto fail3; }
    if (op == 1u) {
        if (r != (int)val) { err = 0xDDu; goto fail3; }
        ram[3u + slot] = key | val;
        persist_ctl(ram, slot == cnt ? cnt + 1u : cnt);
    }
    pkt[8] = 0xAAu; pkt[11] = (uint8_t)r;
    return;
fail3:
    pkt[0] = 3u; pkt[8] = err;
    return;
bad:
    pkt[0] = 5u;
}

void post_mode_tail(uint32_t tail_reg, uint32_t tail_val) {
    STOCK_SPI_WRITE(tail_reg, tail_val);
    volatile uint32_t *ram = PERSIST_RAM_BASE;
    uint32_t cnt = persist_ctl(ram, 0xFFu);
    for (uint32_t i = 0u; i < cnt; i++) {
        uint32_t e = ram[3u + i];
        if ((e >> 16) <= 0x18u && (uint8_t)(e >> 8) < 0x7Fu) spi_op(e, 2u);
    }
}
