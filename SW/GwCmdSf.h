/*
 * Filename: GwCmdSf.h
 * @brief: Master (gateway) command frame 0xC0 -> DC-DC converter (slave).
 *         The master sends setpoint, relay requests, fan mode and fan duty cyclically.
 *         - apply rule : a signal is applied only when its value CHANGED compared to the previous
 *                        valid master frame (the first valid frame after a reset applies all signals).
 *                        A UDS write therefore keeps its value until the master sends a new one.
 *         - extended   : while the extended diagnostic session is active the frame is checked but NOT applied (tester wins).
 *         - timeout    : no valid frame for 500 ms (armed by the first valid frame) -> DTC only,
 *                        the last values are kept, the converter is not disabled, no safe state.
 *         - errors     : wrong alive counter -> frame rejected + DTC; wrong checksum -> DTC.
 *         Compile it out with GWCMD_ENABLED = 0.
 */
#ifndef GWCMDSF_H
#define GWCMDSF_H

#include <stdint.h>
#include <stdbool.h>

#ifndef GWCMD_ENABLED
#define GWCMD_ENABLED  1
#endif

/* Master command frame (master -> ECU, 12 bytes like every other frame, values big-endian)
 *   [0]     0xC0
 *   [1..2]  Setpoint_V   (u16, volts, same unit as 0xA3 Setpoint_V)
 *   [3]     RelayCmd     (bit0 = relay in, bit1 = relay out, level request: 1 = closed)
 *   [4]     FanMode      (0 = auto, 1 = manual)
 *   [5]     FanDuty      (0..100 %, used in manual mode)
 *   [6..8]  reserved (0)
 *   [9]     AliveCt      (rolling counter 0..15 in the low nibble)
 *   [10]    checksum, [11] 0x0D
 */
#define GWCMD_FRAME_ID          0xC0U

#define GWCMD_IDX_SETPOINT_H    1U
#define GWCMD_IDX_SETPOINT_L    2U
#define GWCMD_IDX_RELAY         3U
#define GWCMD_IDX_FAN_MODE      4U
#define GWCMD_IDX_FAN_DUTY      5U
#define GWCMD_IDX_ALIVE         9U

#define GWCMD_RELAY_IN_BIT      0x01U
#define GWCMD_RELAY_OUT_BIT     0x02U
#define GWCMD_ALIVE_MASK        0x0FU

/* Supervision, GwCmd_MainFunction() runs every 100 ms */
#define GWCMD_TIMEOUT_TICKS     5U      /* 5 x 100 ms without a valid frame -> timeout fault */
#define GWCMD_ERR_HOLD_TICKS    11U     /* 1.1 s: alive / checksum error stays visible to the DEM long enough to
                                           pass its debounce (DemSf runs every 10 ms, threshold 100 = 1 s) */

/* Fault flags, also the "mode" of the DEM monitor DemSf_Monitor_GwCmd() */
#define GWCMD_FLT_TIMEOUT       0x01U
#define GWCMD_FLT_ALIVE         0x02U
#define GWCMD_FLT_CHECKSUM      0x04U

#if GWCMD_ENABLED

#ifdef __cplusplus
extern "C" {
#endif

/** Resets the supervision state (call once from EcuM init). */
void GwCmd_Init(void);

/** Called every 100 ms: timeout supervision and error hold timers. Any ECU state. */
void GwCmd_MainFunction(void);

/** Called by the PduR for 0xC0 (ignored while the ECU is in SLEEP). */
void GwCmd_RxIndication(const uint8_t *pdu_ptr);

/** Called by ComSf when a frame starting with 0xC0 and ending with 0x0D has a wrong checksum. */
void GwCmd_ChecksumError(void);

/** Active fault flags (GWCMD_FLT_*), read by the DEM monitor. */
uint8_t GwCmd_GetFaultFlags(void);

#ifdef __cplusplus
}
#endif

#else   /* compiled out: everything collapses to a no-op */

#define GwCmd_Init()               ((void)0)
#define GwCmd_MainFunction()       ((void)0)
#define GwCmd_RxIndication(p)      ((void)(p))
#define GwCmd_ChecksumError()      ((void)0)
#define GwCmd_GetFaultFlags()      (0U)

#endif  /* GWCMD_ENABLED */

#endif  /* GWCMDSF_H */
