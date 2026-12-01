/*
 * Reset-button hook for the WTC181 V2 second bootloader (normal_boot,
 * U-Boot 1.1.3 Jun 25 2021 12:42:28). Part 1: the stub.
 *
 * It replaces the text of the "nand" usage string at link address 0xa0815dd0
 * and is called from the main loop instead of the function at 0xa080c9e4
 * (the one that sets bootcmd from boot_flag): the `bal` at 0xa080d128 is
 * retargeted, the `lw t9, 0x2b4(gp)` in front of it stays.
 *
 * The stub runs on every boot, inside the relocated copy of U-Boot, so it is
 * position independent and as short as possible:
 *   1. call the original function;
 *   2. switch the UART3 pin group to GPIO and make GPIO 8 (reset button,
 *      active low) an input;
 *   3. read the button 524288 times. One high sample means "not held":
 *      return, the boot goes on unchanged;
 *   4. held: add up the words of part 2 (the cave). The sum must be zero.
 *      If it is not, return as well;
 *   5. call the cave at its load address in KSEG1.
 */
#include "addr.h"
	.set	noreorder
	.set	noat
	.text
	.globl	_start
_start:
	addiu	$sp, $sp, -0x20
	sw	$ra, 0x1c($sp)
	sw	$gp, 0x18($sp)
	jalr	$t9			/* original: bootcmd from boot_flag */
	nop
	lui	$t0, 0xbe00
	lw	$t1, 0x60($t0)		/* GPIOMODE */
	addiu	$t2, $zero, -0x19
	and	$t1, $t1, $t2
	ori	$t1, $t1, 0x8		/* UART3_MODE = GPIO (GPIO 5..8) */
	sw	$t1, 0x60($t0)
	lw	$t1, 0x600($t0)		/* GPIO_CTRL_0, 1 = output */
	addiu	$t2, $zero, -0x101
	and	$t1, $t1, $t2
	sw	$t1, 0x600($t0)
	lui	$t3, 0x8
1:	lw	$t1, 0x620($t0)		/* GPIO_DATA_0 */
	andi	$t1, $t1, 0x100
	bnez	$t1, 9f
	addiu	$t3, $t3, -1
	bnez	$t3, 1b
	nop
	lui	$t9, CAVE_HI
	ori	$t9, $t9, CAVE_LO
	move	$t4, $t9
	addiu	$t5, $zero, CAVE_WORDS
	move	$t6, $zero
2:	lw	$t7, 0($t4)
	addiu	$t5, $t5, -1
	addu	$t6, $t6, $t7
	bnez	$t5, 2b
	addiu	$t4, $t4, 4
	bnez	$t6, 9f			/* cave damaged: boot normally */
	lw	$gp, 0x18($sp)
	jalr	$t9
	nop
9:	lw	$ra, 0x1c($sp)
	jr	$ra
	addiu	$sp, $sp, 0x20
