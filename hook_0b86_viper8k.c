/* Viper 8K (0091, v1.03.01_r1, PAW3399, Cortex-M4) combined 0B:86 livehook + replay.
 * Compacted into INIT cave (0x2000EA54..0x2000EC72, 542 B).
 * Note: Viper 8K STOCK_SPI_READ takes (uint32_t reg, uint8_t *out_val) and returns status.
 * Offline Unicorn simulation only. No hardware/flashing claims.
 */
#include <stdint.h>

#define PKT_BUF          ((volatile uint8_t *)0x04003038u)
#define PERSIST_RAM_BASE ((volatile uint32_t *)0x04005800u)
#define PERSIST_MAGIC1   0x56384B31u /* "V8K1" */
#define PERSIST_MAGIC2   0xA9C7B4CEu /* ~PERSIST_MAGIC1 */
#define PERSIST_MAX      16u

typedef void (*void_fn)(void);
typedef uint32_t (*spi_read_fn)(uint32_t reg, uint8_t *out_val);
typedef uint32_t (*spi_write_fn)(uint32_t reg, uint32_t val);

#define STOCK_0B_HANDLER ((void_fn)0x2000D639u)
#define STOCK_SPI_READ   ((spi_read_fn)0x2000F105u)
#define STOCK_SPI_WRITE  ((spi_write_fn)0x2000F195u)

__attribute__((noinline))
static uint32_t persist_cnt(volatile uint32_t *ram) {
    return (ram[0] == PERSIST_MAGIC1 && ram[1] == PERSIST_MAGIC2 && ram[2] <= PERSIST_MAX) ? ram[2] : 0u;
}

__attribute__((noinline))
static uint8_t spi_op(uint8_t bank, uint8_t reg, uint8_t val, uint32_t mode) {
    /* mode: 0=write, 1=read, 2=replay(with 0D:48 bit0 RMW) */
    uint8_t cur = 0u;
    if (bank) STOCK_SPI_WRITE(0x7Fu, bank);
    if (mode == 1u) {
        STOCK_SPI_READ(reg, &cur);
        val = cur;
    } else {
        if (mode == 2u && bank == 0x0Du && reg == 0x48u) {
            STOCK_SPI_READ(reg, &cur);
            val = (uint8_t)((cur & 0xFEu) | (val & 0x01u));
        }
        STOCK_SPI_WRITE(reg, val);
    }
    if (bank) STOCK_SPI_WRITE(0x7Fu, 0u);
    return val;
}

void overlay(void) {
    volatile uint8_t *pkt = PKT_BUF;
    if (pkt[6] != 0x0Bu || pkt[7] != 0x86u) {
        STOCK_0B_HANDLER();
        return;
    }

    uint8_t op = pkt[8], bank = pkt[9], reg = pkt[10], val = pkt[11];
    if (pkt[5] != 4u || (uint8_t)(op - 1u) > 3u) {
        pkt[0] = 5u;
        return;
    }

    volatile uint32_t *ram = PERSIST_RAM_BASE;
    if (op >= 3u) {
        uint8_t out = 0u;
        if (op == 3u) {
            ram[0] = PERSIST_MAGIC1;
            ram[1] = PERSIST_MAGIC2;
            ram[2] = 0u;
        } else {
            out = (uint8_t)persist_cnt(ram);
        }
        pkt[8] = 0xAAu; pkt[9] = 0u; pkt[10] = 0u; pkt[11] = out;
        return;
    }

    if (bank > 0x18u || reg >= 0x7Fu) {
        pkt[0] = 5u;
        return;
    }

    if (op == 1u) {
        uint32_t key = ((uint32_t)bank << 16) | ((uint32_t)reg << 8);
        uint32_t cnt = persist_cnt(ram), slot = cnt;
        for (uint32_t i = 0u; i < cnt; i++) {
            if ((ram[3u + i] & 0xFFFF00u) == key) { slot = i; break; }
        }
        if (slot >= PERSIST_MAX) {
            pkt[0] = 3u; pkt[8] = 0xEEu;
            return;
        }
        spi_op(bank, reg, val, 0u);
        ram[0] = PERSIST_MAGIC1;
        ram[1] = PERSIST_MAGIC2;
        ram[3u + slot] = key | (uint32_t)val;
        if (slot == cnt) ram[2] = cnt + 1u;
    } else {
        val = spi_op(bank, reg, 0u, 1u);
    }
    pkt[8] = 0xAAu; pkt[9] = bank; pkt[10] = reg; pkt[11] = val;
}

void post_mode_tail(uint32_t tail_reg, uint32_t tail_val) {
    STOCK_SPI_WRITE(tail_reg, tail_val);
    volatile uint32_t *ram = PERSIST_RAM_BASE;
    uint32_t cnt = persist_cnt(ram);
    for (uint32_t i = 0u; i < cnt; i++) {
        uint32_t e = ram[3u + i];
        uint8_t bank = (uint8_t)(e >> 16), reg = (uint8_t)(e >> 8);
        if (bank <= 0x18u && reg < 0x7Fu) {
            spi_op(bank, reg, (uint8_t)e, 2u);
        }
    }
}
