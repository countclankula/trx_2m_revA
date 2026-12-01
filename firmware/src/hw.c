/* Clock tree, GPIO, SysTick, I2C1, SPI1, ADC1, DAC1, TIM4 encoder – register level. */
#include "board.h"
#include "hw.h"

volatile uint32_t g_ms;

void SysTick_Handler(void) { g_ms++; radio_tick_1ms(); }

void delay_ms(uint32_t ms) { uint32_t t = g_ms; while ((g_ms - t) < ms) { __WFI(); } }
void delay_us(uint32_t us)
{
    /* DWT cycle counter */
    uint32_t start = DWT->CYCCNT, n = us * (SYSCLK_HZ / 1000000u);
    while ((DWT->CYCCNT - start) < n) { }
}

/* ------------------------------------------------------------------ clocks */
void clock_init(void)
{
    /* Supply: LDO, VOS1 (enough for 400 MHz) */
    PWR->CR3 = (PWR->CR3 & ~(PWR_CR3_SCUEN | PWR_CR3_BYPASS)) | PWR_CR3_LDOEN;
    while (!(PWR->CSR1 & PWR_CSR1_ACTVOSRDY)) { }
    PWR->D3CR = (PWR->D3CR & ~PWR_D3CR_VOS) | (3u << PWR_D3CR_VOS_Pos);   /* VOS1 */
    while (!(PWR->D3CR & PWR_D3CR_VOSRDY)) { }

    /* HSE on (crystal) */
    RCC->CR |= RCC_CR_HSEON;
    while (!(RCC->CR & RCC_CR_HSERDY)) { }

    /* PLL source HSE, DIVM1 = 5, DIVM2 = 5 -> 5 MHz reference */
    RCC->PLLCKSELR = (2u << RCC_PLLCKSELR_PLLSRC_Pos) | (5u << RCC_PLLCKSELR_DIVM1_Pos) | (5u << RCC_PLLCKSELR_DIVM2_Pos)
                   | (5u << RCC_PLLCKSELR_DIVM3_Pos);
    /* PLL1: VCO 800 MHz (wide, 4-8 MHz input range), P/2 = 400 MHz, Q/40 = 20 MHz (SPI), R/2 */
    RCC->PLLCFGR = (2u << RCC_PLLCFGR_PLL1RGE_Pos) | RCC_PLLCFGR_DIVP1EN | RCC_PLLCFGR_DIVQ1EN
                 | (2u << RCC_PLLCFGR_PLL2RGE_Pos) | RCC_PLLCFGR_DIVP2EN | RCC_PLLCFGR_PLL2FRACEN;
    RCC->PLL1DIVR = ((160u - 1) << RCC_PLL1DIVR_N1_Pos) | ((2u - 1) << RCC_PLL1DIVR_P1_Pos)
                  | ((40u - 1) << RCC_PLL1DIVR_Q1_Pos) | ((2u - 1) << RCC_PLL1DIVR_R1_Pos);
    /* PLL2: 5 MHz * (78 + 5269/8192) = 393.216 MHz, P/8 = 49.152 MHz -> SAI1 kernel (48 kHz * 1024) */
    RCC->PLL2FRACR = 5269u << RCC_PLL2FRACR_FRACN2_Pos;
    RCC->PLL2DIVR = ((78u - 1) << RCC_PLL2DIVR_N2_Pos) | ((8u - 1) << RCC_PLL2DIVR_P2_Pos)
                  | ((2u - 1) << RCC_PLL2DIVR_Q2_Pos) | ((2u - 1) << RCC_PLL2DIVR_R2_Pos);
    RCC->CR |= RCC_CR_PLL1ON | RCC_CR_PLL2ON;
    while ((RCC->CR & (RCC_CR_PLL1RDY | RCC_CR_PLL2RDY)) != (RCC_CR_PLL1RDY | RCC_CR_PLL2RDY)) { }

    /* Flash: 2 wait states + programming delay for 200 MHz AXI at VOS1 */
    FLASH->ACR = (2u << FLASH_ACR_LATENCY_Pos) | (2u << FLASH_ACR_WRHIGHFREQ_Pos);
    while ((FLASH->ACR & FLASH_ACR_LATENCY) != 2u) { }

    /* Bus dividers: HPRE /2 (200 MHz), all APB /2 (100 MHz) */
    RCC->D1CFGR = (8u << RCC_D1CFGR_HPRE_Pos) | (4u << RCC_D1CFGR_D1PPRE_Pos);
    RCC->D2CFGR = (4u << RCC_D2CFGR_D2PPRE1_Pos) | (4u << RCC_D2CFGR_D2PPRE2_Pos);
    RCC->D3CFGR = (4u << RCC_D3CFGR_D3PPRE_Pos);

    /* Switch SYSCLK to PLL1 */
    RCC->CFGR = (RCC->CFGR & ~RCC_CFGR_SW) | (3u << RCC_CFGR_SW_Pos);
    while ((RCC->CFGR & RCC_CFGR_SWS) != (3u << RCC_CFGR_SWS_Pos)) { }
    SystemCoreClock = SYSCLK_HZ;

    /* Kernel clocks: SAI1 <- PLL2P, SPI1 <- PLL1Q (default), I2C1 <- PCLK1 (default), ADC <- per_ck (HSI 64 MHz) */
    RCC->D2CCIP1R = (RCC->D2CCIP1R & ~RCC_D2CCIP1R_SAI1SEL) | (1u << RCC_D2CCIP1R_SAI1SEL_Pos);
    RCC->D3CCIPR = (RCC->D3CCIPR & ~RCC_D3CCIPR_ADCSEL) | (2u << RCC_D3CCIPR_ADCSEL_Pos);

    /* Peripheral clocks */
    RCC->AHB4ENR |= RCC_AHB4ENR_GPIOAEN | RCC_AHB4ENR_GPIOBEN | RCC_AHB4ENR_GPIOCEN | RCC_AHB4ENR_GPIODEN
                  | RCC_AHB4ENR_GPIOEEN | RCC_AHB4ENR_GPIOHEN;
    RCC->AHB2ENR |= RCC_AHB2ENR_D2SRAM1EN | RCC_AHB2ENR_D2SRAM2EN | RCC_AHB2ENR_D2SRAM3EN;
    RCC->AHB1ENR |= RCC_AHB1ENR_DMA1EN | RCC_AHB1ENR_ADC12EN;
    RCC->APB1LENR |= RCC_APB1LENR_I2C1EN | RCC_APB1LENR_TIM4EN | RCC_APB1LENR_TIM6EN | RCC_APB1LENR_DAC12EN;
    RCC->APB2ENR |= RCC_APB2ENR_SPI1EN | RCC_APB2ENR_SAI1EN;
    __DSB();

    /* Cycle counter for delay_us */
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT = 0; DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;

    SysTick_Config(SYSCLK_HZ / 1000u);
    NVIC_SetPriority(SysTick_IRQn, 6);
}

/* ------------------------------------------------------------------ GPIO */
static void gpio_mode(GPIO_TypeDef *g, int pin, int mode, int af, int pull, int speed)
{
    g->MODER   = (g->MODER   & ~(3u << (pin * 2))) | ((uint32_t)mode << (pin * 2));
    g->PUPDR   = (g->PUPDR   & ~(3u << (pin * 2))) | ((uint32_t)pull << (pin * 2));
    g->OSPEEDR = (g->OSPEEDR & ~(3u << (pin * 2))) | ((uint32_t)speed << (pin * 2));
    if (pin < 8) g->AFR[0] = (g->AFR[0] & ~(0xFu << (pin * 4)))       | ((uint32_t)af << (pin * 4));
    else         g->AFR[1] = (g->AFR[1] & ~(0xFu << ((pin - 8) * 4))) | ((uint32_t)af << ((pin - 8) * 4));
}
enum { IN = 0, OUT = 1, AF = 2, AN = 3 };

void gpio_init(void)
{
    /* safe RF state first: everything off, mux sections disabled */
    pin_clr(P_TX_EN); pin_clr(P_RX_EN); pin_set(P_TX_OE); pin_set(P_RX_OE);
    pin_clr(P_PA_EN); pin_clr(P_AMP_EN); pin_clr(P_COD_RST); pin_clr(P_LED); pin_clr(P_LCD_CS);
    pin_t outs[] = { P_TX_EN, P_RX_EN, P_TX_OE, P_RX_OE, P_PA_EN, P_AMP_EN, P_COD_RST, P_LED, P_LCD_CS };
    for (unsigned i = 0; i < sizeof outs / sizeof outs[0]; i++) gpio_mode(outs[i].port, outs[i].pin, OUT, 0, 0, 1);
    pin_t ins[] = { P_CHG_INT, P_PH_DET, P_ENC_SW, P_BTN_MODE, P_BTN_FILT, P_PTT, P_KEY_DIT, P_KEY_DAH };
    for (unsigned i = 0; i < sizeof ins / sizeof ins[0]; i++) gpio_mode(ins[i].port, ins[i].pin, IN, 0, 1, 0);

    /* SAI1 block A/B: PE2 MCLK_A, PE3 SD_B, PE4 FS_A, PE5 SCK_A, PE6 SD_A – AF6 */
    for (int p = 2; p <= 6; p++) gpio_mode(GPIOE, p, AF, 6, 0, 2);
    /* I2C1: PB6 SCL, PB7 SDA – AF4, open drain (external 4.7k pull-ups) */
    GPIOB->OTYPER |= (1u << 6) | (1u << 7);
    gpio_mode(GPIOB, 6, AF, 4, 0, 1); gpio_mode(GPIOB, 7, AF, 4, 0, 1);
    /* SPI1: PA5 SCK, PA7 MOSI – AF5 */
    gpio_mode(GPIOA, 5, AF, 5, 0, 1); gpio_mode(GPIOA, 7, AF, 5, 0, 1);
    /* TIM4 encoder: PD12, PD13 – AF2 */
    gpio_mode(GPIOD, 12, AF, 2, 1, 0); gpio_mode(GPIOD, 13, AF, 2, 1, 0);
    /* analog: PA4 DAC1_OUT1 (sidetone), PC0 ADC (VRAD sense) */
    gpio_mode(GPIOA, 4, AN, 0, 0, 0); gpio_mode(GPIOC, 0, AN, 0, 0, 0);
}

/* ------------------------------------------------------------------ I2C1 (~400 kHz) */
void i2c_init(void)
{
    I2C1->CR1 = 0;
    /* PCLK1 = 100 MHz: PRESC 4 (50 ns), SCLDEL 3, SDADEL 2, SCLH 15 (0.8 us), SCLL 25 (1.3 us) -> ~400 kHz */
    I2C1->TIMINGR = (4u << 28) | (3u << 20) | (2u << 16) | (15u << 8) | 25u;
    I2C1->CR1 = I2C_CR1_PE;
}

static bool i2c_wait(uint32_t flag)
{
    uint32_t t = g_ms;
    while (!(I2C1->ISR & flag)) {
        if (I2C1->ISR & I2C_ISR_NACKF) { I2C1->ICR = I2C_ICR_NACKCF; I2C1->ICR = I2C_ICR_STOPCF; return false; }
        if ((g_ms - t) > 20) return false;
    }
    return true;
}

bool i2c_write(uint8_t addr, const uint8_t *d, unsigned n)
{
    I2C1->CR2 = ((uint32_t)addr << 1) | (n << I2C_CR2_NBYTES_Pos) | I2C_CR2_AUTOEND | I2C_CR2_START;
    for (unsigned i = 0; i < n; i++) {
        if (!i2c_wait(I2C_ISR_TXIS)) return false;
        I2C1->TXDR = d[i];
    }
    if (!i2c_wait(I2C_ISR_STOPF)) return false;
    I2C1->ICR = I2C_ICR_STOPCF;
    return true;
}

bool i2c_write_reg(uint8_t addr, uint8_t reg, uint8_t val)
{
    uint8_t b[2] = { reg, val };
    return i2c_write(addr, b, 2);
}

bool i2c_read_regs(uint8_t addr, uint8_t reg, uint8_t *d, unsigned n)
{
    I2C1->CR2 = ((uint32_t)addr << 1) | (1u << I2C_CR2_NBYTES_Pos) | I2C_CR2_START;
    if (!i2c_wait(I2C_ISR_TXIS)) return false;
    I2C1->TXDR = reg;
    if (!i2c_wait(I2C_ISR_TC)) return false;
    I2C1->CR2 = ((uint32_t)addr << 1) | I2C_CR2_RD_WRN | (n << I2C_CR2_NBYTES_Pos) | I2C_CR2_AUTOEND | I2C_CR2_START;
    for (unsigned i = 0; i < n; i++) {
        if (!i2c_wait(I2C_ISR_RXNE)) return false;
        d[i] = (uint8_t)I2C1->RXDR;
    }
    if (!i2c_wait(I2C_ISR_STOPF)) return false;
    I2C1->ICR = I2C_ICR_STOPCF;
    return true;
}

/* ------------------------------------------------------------------ SPI1 (LCD, TX only, LSB first) */
void spi_init(void)
{
    SPI1->CR1 = 0;
    /* 20 MHz kernel / 32 = 625 kHz, 8-bit, master, LSB first, mode 0, software NSS */
    SPI1->CFG1 = (4u << SPI_CFG1_MBR_Pos) | (7u << SPI_CFG1_DSIZE_Pos);
    SPI1->CFG2 = SPI_CFG2_MASTER | SPI_CFG2_SSM | SPI_CFG2_LSBFRST | SPI_CFG2_AFCNTR | (1u << SPI_CFG2_COMM_Pos);
    SPI1->CR1 = SPI_CR1_SSI;
}

void spi_send(const uint8_t *d, unsigned n)
{
    SPI1->CR2 = n;
    SPI1->CR1 |= SPI_CR1_SPE;
    SPI1->CR1 |= SPI_CR1_CSTART;
    for (unsigned i = 0; i < n; i++) {
        while (!(SPI1->SR & SPI_SR_TXP)) { }
        *(volatile uint8_t *)&SPI1->TXDR = d[i];
    }
    while (!(SPI1->SR & SPI_SR_EOT)) { }
    SPI1->IFCR = SPI_IFCR_EOTC | SPI_IFCR_TXTFC;
    SPI1->CR1 &= ~SPI_CR1_SPE;
}

/* ------------------------------------------------------------------ ADC1 (PC0 = INP10, VRAD/5.545) */
void adc_init(void)
{
    ADC12_COMMON->CCR = (2u << ADC_CCR_PRESC_Pos);        /* per_ck 64 MHz / 4 = 16 MHz, async */
    ADC1->CR &= ~ADC_CR_DEEPPWD;
    ADC1->CR |= ADC_CR_ADVREGEN;
    delay_us(20);
    ADC1->CR = (ADC1->CR & ~ADC_CR_BOOST) | (2u << ADC_CR_BOOST_Pos);
    ADC1->CR |= ADC_CR_ADCALLIN;
    ADC1->CR |= ADC_CR_ADCAL;
    while (ADC1->CR & ADC_CR_ADCAL) { }
    ADC1->PCSEL |= 1u << 10;
    ADC1->SQR1 = (10u << ADC_SQR1_SQ1_Pos);               /* 1 conversion, channel 10 */
    ADC1->SMPR2 = (6u << ADC_SMPR2_SMP10_Pos);            /* 387.5 cycles */
    ADC1->CFGR = (0u << ADC_CFGR_RES_Pos);                /* 16-bit */
    ADC1->ISR = ADC_ISR_ADRDY;
    ADC1->CR |= ADC_CR_ADEN;
    while (!(ADC1->ISR & ADC_ISR_ADRDY)) { }
}

float adc_vrad(void)
{
    ADC1->CR |= ADC_CR_ADSTART;
    uint32_t t = g_ms;
    while (!(ADC1->ISR & ADC_ISR_EOC)) { if ((g_ms - t) > 5) return 0; }
    uint32_t raw = ADC1->DR;
    return (float)raw * (3.3f / 65535.0f) * ((100.0f + 22.0f) / 22.0f);
}

/* ------------------------------------------------------------------ TIM4 quadrature encoder */
void encoder_init(void)
{
    TIM4->CR1 = 0;
    TIM4->SMCR = 3u << TIM_SMCR_SMS_Pos;                                   /* encoder mode 3 */
    TIM4->CCMR1 = (1u << TIM_CCMR1_CC1S_Pos) | (1u << TIM_CCMR1_CC2S_Pos)
                | (0xFu << TIM_CCMR1_IC1F_Pos) | (0xFu << TIM_CCMR1_IC2F_Pos);
    TIM4->ARR = 0xFFFF;
    TIM4->CNT = 0x8000;
    TIM4->CR1 = TIM_CR1_CEN;
}

int encoder_delta(void)
{
    /* PEC11R: 4 counts per detent */
    static uint16_t last = 0x8000;
    static int acc;
    uint16_t now = (uint16_t)TIM4->CNT;
    acc += (int16_t)(now - last);
    last = now;
    int d = acc / 4;
    acc -= d * 4;
    return d;
}

/* ------------------------------------------------------------------ DAC1 + TIM6 + DMA sidetone */
#define ST_LEN 480                       /* 7 cycles of 700 Hz at 48 kHz */
static uint16_t st_table[ST_LEN] __attribute__((section(".dma_buf"), aligned(32)));

void sidetone_init(float hz, float level)
{
    int cycles = (int)(hz * ST_LEN / (float)FS_HZ + 0.5f);
    if (cycles < 1) cycles = 1;
    for (int i = 0; i < ST_LEN; i++) {
        float s = __builtin_sinf(2.0f * 3.14159265f * cycles * i / ST_LEN);
        st_table[i] = (uint16_t)(2048 + s * level * 1800);
    }
    TIM6->CR1 = 0;
    TIM6->PSC = 0;
    TIM6->ARR = (2u * PCLK_HZ) / FS_HZ - 1;     /* timer clock = 2 x PCLK1 */
    TIM6->CR2 = 2u << TIM_CR2_MMS_Pos;          /* TRGO on update */

    DMAMUX1_Channel2->CCR = 67;                 /* dac_ch1_dma */
    DMA1_Stream2->CR = 0;
    DMA1_Stream2->PAR = (uint32_t)&DAC1->DHR12R1;
    DMA1_Stream2->M0AR = (uint32_t)st_table;
    DMA1_Stream2->NDTR = ST_LEN;
    DMA1_Stream2->CR = (1u << DMA_SxCR_DIR_Pos) | DMA_SxCR_CIRC | DMA_SxCR_MINC
                     | (1u << DMA_SxCR_PSIZE_Pos) | (1u << DMA_SxCR_MSIZE_Pos);
    DMA1_Stream2->CR |= DMA_SxCR_EN;

    DAC1->MCR = 0;                              /* buffer on, normal mode */
    DAC1->CR = DAC_CR_DMAEN1 | DAC_CR_TEN1 | (5u << DAC_CR_TSEL1_Pos) | DAC_CR_EN1;   /* TSEL 5 = TIM6_TRGO */
    DAC1->DHR12R1 = 2048;
}

void sidetone_on(bool on)
{
    if (on) { TIM6->CNT = 0; TIM6->CR1 |= TIM_CR1_CEN; }
    else    { TIM6->CR1 &= ~TIM_CR1_CEN; DAC1->DHR12R1 = 2048; }
}
