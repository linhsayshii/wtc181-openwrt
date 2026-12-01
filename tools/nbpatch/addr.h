/* Addresses for normal_boot, U-Boot 1.1.3 (Jun 25 2021 - 12:42:28), linked at 0xa0800000. */
#define STUB		0xa0815dd0	/* inside the old "nand usage" string */
#define CAVE		0xa0818800	/* partition offset 0x1d800 */
#define CAVE_HI		0xa081
#define CAVE_LO		0x8800
#define CAVE_WORDS	160		/* 0x280 bytes, last word makes the sum zero */
#define RECOVERY_FILE	"wtc181-recovery.bin"
