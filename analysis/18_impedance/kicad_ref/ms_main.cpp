// Drives KiCad's microstrip Analyse(). stdin: w h t er tand freq sigma rough (SI, metres), one case per line.
// stdout: Z0, eps_eff, conductor loss (dB/m), dielectric loss (dB/m), static Z0.
#include <cstdio>
#include <transline_calculations/microstrip.h>
using P = TRANSLINE_PARAMETERS;
int main()
{
    double w, h, t, er, tand, f, sigma, rough;
    while( scanf( "%lf %lf %lf %lf %lf %lf %lf %lf", &w, &h, &t, &er, &tand, &f, &sigma, &rough ) == 8 )
    {
        MICROSTRIP m;
        m.SetParameter( P::PHYS_WIDTH, w ); m.SetParameter( P::H, h ); m.SetParameter( P::H_T, 1e20 );
        m.SetParameter( P::T, t ); m.SetParameter( P::EPSILONR, er ); m.SetParameter( P::TAND, tand );
        m.SetParameter( P::FREQUENCY, f ); m.SetParameter( P::SIGMA, sigma ); m.SetParameter( P::ROUGH, rough );
        m.SetParameter( P::MUR, 1.0 ); m.SetParameter( P::PHYS_LEN, 1.0 );
        m.SetParameter( P::Z0, 50 ); m.SetParameter( P::ANG_L, 0 );
        m.Analyse();
        printf( "%.6f %.6f %.6f %.6f %.6f\n", m.GetParameter( P::Z0 ), m.GetParameter( P::EPSILON_EFF ),
                m.GetParameter( P::ATTEN_COND ), m.GetParameter( P::ATTEN_DILECTRIC ), m.Z0_0 );
    }
}
