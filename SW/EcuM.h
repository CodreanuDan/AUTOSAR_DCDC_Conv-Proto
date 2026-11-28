/*
 * Filename: EcuM.h
 * @brief: Contains state definitions and function prototypes for ECU State Manager (EcuM)
 * @author: Codreanu Dan ( Senior Project Architect: ComplicatedAsFuckEngineeringSolutions SRL (CAFES SRL)) 
 */

#ifndef ECUM_H
#define ECUM_H

/* Core libs */
#include <stdint.h>
#include <stdbool.h>
#include <avr/wdt.h>

/* Project specific libs */
#include "StdTypes.h"

/* C++ Guards for normal inclusion */
#ifdef __cplusplus
extern "C" {
#endif

/*******************************************************
 *            TYPE DEFINITIONS & MACROS
 *******************************************************/

/**
 * @brief ECU Operating States
 */
typedef enum {
    ECUM_STATE_STARTUP,     /* System initialization phase */
    ECUM_STATE_RUN,         /* Normal operational run state */
    ECUM_STATE_SHUTDOWN,    /* Safe shutdown and non-volatile storage save */
	ECUM_STATE_PRE_SLEEP,   /* Actuation/sensing already off, TX still alive for the grace window */
    ECUM_STATE_SLEEP        /* Low power sleep mode */
} EcuM_StateType;

/**
 * @brief ECU Reset Request Types
 */
typedef enum {
    ECUM_RESET_NONE,
    ECUM_RESET_SOFT,   /* UDS 11 02 key off/on: ordered shutdown, NvM saved, then reset */
    ECUM_RESET_HARD    /* UDS 11 01 hard reset: like losing KL30, NO NvM save */
} EcuM_ResetType;

typedef enum {
    ECUM_RESETCAUSE_POWER_ON = 0,
    ECUM_RESETCAUSE_EXTERNAL = 1,
    ECUM_RESETCAUSE_BROWN_OUT = 2,
    ECUM_RESETCAUSE_WATCHDOG = 3,        /* not requested by the application = fault */
    ECUM_RESETCAUSE_UDS_KEY_OFF_ON = 4,  /* 11 02 */
    ECUM_RESETCAUSE_UDS_HARD = 5         /* 11 01 */
} EcuM_ResetCauseType;

EcuM_ResetCauseType EcuM_GetResetCause(void);

/*******************************************************
 *             START OF FUNCTION PROTOTYPES
 *******************************************************/

/**
 * Function name: EcuM_Init
 * @brief Executes startup sequence: initializes MCAL drivers, NvM, BSW, and RTE.
 * @param: void
 * @return: void
 */
void EcuM_Init(void);

/**
 * Function name: EcuM_MainFunction
 * @brief Central state machine scheduler running main background loops.
 * @param: void
 * @return: void
 */
void EcuM_MainFunction(void);

/**
 * Function name: EcuM_SetResetRequest
 * @brief Sets the requested reset type flag (called by DcmSf for UDS 0x11).
 * @param: EcuM_ResetType reset_type
 * @return: void
 */
void EcuM_SetResetRequest(EcuM_ResetType reset_type);

/**
 * Function name: EcuM_GetState
 * @brief Returns the current operational state of the ECU.
 * @param: void
 * @return: EcuM_StateType
 */
EcuM_StateType EcuM_GetState(void);

void EcuM_RequestSleep(void);
void EcuM_RequestWake(void);

/************* END OF FUNCTION PROTOTYPES ************/

#ifdef __cplusplus
}
#endif

#endif /* ECUM_H */