/* SAI1: block A = master transmitter (-> codec DIN), block B = synchronous slave receiver (<- codec DOUT).
 * I2S, 2 x 32-bit slots, 24-bit data (left aligned), 48 kHz, MCLK = 256 fs = 12.288 MHz.
 * DMA1 Stream0 (SAI1_A, mem->periph) and Stream1 (SAI1_B, periph->mem), circular double buffers in D2 SRAM.
 * Processing runs in the RX DMA half/complete interrupt. D-cache is left off, so no cache maintenance. */
#include "board.h"
#include "hw.h"

static int32_t tx_buf[2 * AUDIO_BLOCK * 2] __attribute__((section(".dma_buf"), aligned(32)));
static int32_t rx_buf[2 * AUDIO_BLOCK * 2] __attribute__((section(".dma_buf"), aligned(32)));
static float fin[AUDIO_BLOCK * 2], fout[AUDIO_BLOCK * 2];

#define FULL_SCALE 2147483648.0f

void audio_init(void)
{
    SAI1_Block_A->CR1 = 0; SAI1_Block_B->CR1 = 0;
    /* block A: master TX, free protocol, DS = 32 bit, CKSTR = 0 for the transmitter (as ST HAL does for I2S TX),
     * MCKDIV = 4: 49.152 MHz / (4 * 256) = 48 kHz, MCLK out enabled (NOMCK = 0) */
    SAI1_Block_A->CR1 = (0u << SAI_xCR1_MODE_Pos) | (7u << SAI_xCR1_DS_Pos) | (4u << SAI_xCR1_MCKDIV_Pos);
    SAI1_Block_A->CR2 = (1u << SAI_xCR2_FTH_Pos);
    /* frame: 64 bits, FS active 32 bits, FS = channel identification, active low, one bit before first bit (I2S) */
    SAI1_Block_A->FRCR = (63u << SAI_xFRCR_FRL_Pos) | (31u << SAI_xFRCR_FSALL_Pos) | SAI_xFRCR_FSDEF | SAI_xFRCR_FSOFF;
    SAI1_Block_A->SLOTR = (1u << SAI_xSLOTR_NBSLOT_Pos) | (2u << SAI_xSLOTR_SLOTSZ_Pos) | (0x3u << SAI_xSLOTR_SLOTEN_Pos);
    /* block B: slave RX, synchronous with A */
    SAI1_Block_B->CR1 = (3u << SAI_xCR1_MODE_Pos) | (1u << SAI_xCR1_SYNCEN_Pos) | (7u << SAI_xCR1_DS_Pos) | SAI_xCR1_CKSTR;
    SAI1_Block_B->CR2 = (1u << SAI_xCR2_FTH_Pos);
    SAI1_Block_B->FRCR = SAI1_Block_A->FRCR;
    SAI1_Block_B->SLOTR = SAI1_Block_A->SLOTR;

    /* DMAMUX: request 87 = sai1_a_dma, 88 = sai1_b_dma */
    DMAMUX1_Channel0->CCR = 87;
    DMAMUX1_Channel1->CCR = 88;
    DMA1_Stream0->CR = 0; DMA1_Stream1->CR = 0;
    DMA1_Stream0->PAR = (uint32_t)&SAI1_Block_A->DR;
    DMA1_Stream0->M0AR = (uint32_t)tx_buf;
    DMA1_Stream0->NDTR = sizeof tx_buf / 4;
    DMA1_Stream0->CR = (1u << DMA_SxCR_DIR_Pos) | DMA_SxCR_CIRC | DMA_SxCR_MINC | (2u << DMA_SxCR_PSIZE_Pos)
                     | (2u << DMA_SxCR_MSIZE_Pos) | (2u << DMA_SxCR_PL_Pos);
    DMA1_Stream1->PAR = (uint32_t)&SAI1_Block_B->DR;
    DMA1_Stream1->M0AR = (uint32_t)rx_buf;
    DMA1_Stream1->NDTR = sizeof rx_buf / 4;
    DMA1_Stream1->CR = (0u << DMA_SxCR_DIR_Pos) | DMA_SxCR_CIRC | DMA_SxCR_MINC | (2u << DMA_SxCR_PSIZE_Pos)
                     | (2u << DMA_SxCR_MSIZE_Pos) | (3u << DMA_SxCR_PL_Pos) | DMA_SxCR_HTIE | DMA_SxCR_TCIE;
    NVIC_SetPriority(DMA1_Stream1_IRQn, 2);
    NVIC_EnableIRQ(DMA1_Stream1_IRQn);
}

void audio_start(void)
{
    DMA1_Stream0->CR |= DMA_SxCR_EN;
    DMA1_Stream1->CR |= DMA_SxCR_EN;
    SAI1_Block_B->CR1 |= SAI_xCR1_DMAEN | SAI_xCR1_SAIEN;     /* slave first */
    SAI1_Block_A->CR1 |= SAI_xCR1_DMAEN | SAI_xCR1_SAIEN;
}

static void run_block(int half)
{
    const int32_t *src = rx_buf + half * AUDIO_BLOCK * 2;
    int32_t *dst = tx_buf + half * AUDIO_BLOCK * 2;
    for (int i = 0; i < AUDIO_BLOCK * 2; i++) fin[i] = (float)src[i] / FULL_SCALE;
    audio_process(fin, fout, AUDIO_BLOCK);
    for (int i = 0; i < AUDIO_BLOCK * 2; i++) {
        float v = fout[i];
        if (v > 0.999f) v = 0.999f;
        if (v < -0.999f) v = -0.999f;
        dst[i] = (int32_t)(v * FULL_SCALE);
    }
}

void DMA1_Stream1_IRQHandler(void)
{
    uint32_t isr = DMA1->LISR;
    if (isr & DMA_LISR_HTIF1) { DMA1->LIFCR = DMA_LIFCR_CHTIF1; run_block(0); }
    if (isr & DMA_LISR_TCIF1) { DMA1->LIFCR = DMA_LIFCR_CTCIF1; run_block(1); }
    DMA1->LIFCR = DMA_LIFCR_CTEIF1 | DMA_LIFCR_CDMEIF1 | DMA_LIFCR_CFEIF1;
}
