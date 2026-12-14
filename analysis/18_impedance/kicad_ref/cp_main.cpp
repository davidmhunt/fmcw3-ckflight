// Drives KiCad's grounded coplanar waveguide calcAnalyze(). stdin: w s h t er tand freq sigma (SI, metres).
// stdout: Z0, eps_eff, conductor loss (dB/m), dielectric loss (dB/m).
#include <cstdio>
#include "coplanar.h"
int main()
{
    double w, s, h, t, er, tand, f, sigma;
    while( scanf( "%lf %lf %lf %lf %lf %lf %lf %lf", &w, &s, &h, &t, &er, &tand, &f, &sigma ) == 8 )
    {
        GROUNDEDCOPLANAR g;
        double* p = g.m_parameters;
        p[PHYS_WIDTH_PRM] = w; p[PHYS_S_PRM] = s; p[H_PRM] = h; p[T_PRM] = t; p[EPSILONR_PRM] = er;
        p[TAND_PRM] = tand; p[FREQUENCY_PRM] = f; p[SIGMA_PRM] = sigma; p[PHYS_LEN_PRM] = 1.0;
        g.calcAnalyze();
        printf( "%.6f %.6f %.6f %.6f\n", p[Z0_PRM], p[EPSILON_EFF_PRM], p[LOSS_CONDUCTOR_PRM], p[LOSS_DIELECTRIC_PRM] );
    }
}
