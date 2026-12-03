#pragma once
// Stub of KiCad's transline_calculations/microstrip.h: just enough class for the unmodified
// docs/references/files/kicad-10.0.5-microstrip-calcs.cpp to compile and run Analyse().
#include <cmath>
#include <map>
#include "units.h"
enum class TRANSLINE_PARAMETERS { Z0, ANG_L, PHYS_WIDTH, PHYS_LEN, FREQUENCY, EPSILONR, H, H_T, T, TAND,
    SIGMA, ROUGH, MUR, EPSILON_EFF, UNIT_PROP_DELAY, ATTEN_COND, ATTEN_DILECTRIC, SKIN_DEPTH };
enum class TRANSLINE_STATUS { OK, WARNING, TS_ERROR };
struct SYNTHESIZE_OPTS { int x; };
class MICROSTRIP {
public:
    std::map<TRANSLINE_PARAMETERS, double> p;
    double GetParameter( TRANSLINE_PARAMETERS k ) const { return p.at( k ); }
    void SetParameter( TRANSLINE_PARAMETERS k, double v ) { p[k] = v; }
    void SetAnalysisResult( TRANSLINE_PARAMETERS, double, TRANSLINE_STATUS = TRANSLINE_STATUS::OK ) {}
    void SetSynthesisResult( TRANSLINE_PARAMETERS, double, TRANSLINE_STATUS = TRANSLINE_STATUS::OK ) {}
    bool MinimiseZ0Error1D( TRANSLINE_PARAMETERS, TRANSLINE_PARAMETERS ) { return true; }
    double SkinDepth() const
    {
        return 1.0 / sqrt( M_PI * p.at( TRANSLINE_PARAMETERS::FREQUENCY ) * p.at( TRANSLINE_PARAMETERS::MUR )
                           * TRANSLINE_CALCULATIONS::MU0 * p.at( TRANSLINE_PARAMETERS::SIGMA ) );
    }
    double UnitPropagationDelay( double er ) const { return 1e10 * sqrt( er ) / TRANSLINE_CALCULATIONS::C0; }
    void Analyse();
    bool Synthesize( const SYNTHESIZE_OPTS );
    void SetAnalysisResults();
    void SetSynthesisResults();
    double SynthesizeWidth() const;
    static double Z0_dispersion( double, double, double, double, double );
    static double Z0_homogeneous( double );
    static double delta_Z0_cover( double, double );
    static double filling_factor( double, double );
    static double delta_q_cover( double );
    static double delta_q_thickness( double, double );
    static double e_r_effective( double, double );
    static double delta_u_thickness( double, double, double );
    static double e_r_dispersion( double, double, double );
    double conductor_losses() const;
    double dielectric_losses() const;
    void microstrip_Z0();
    void dispersion();
    void attenuation();
    void mur_eff_ms();
    void line_angle();
    double mur_eff = 1, er_eff_0 = 1, Z0_h_1 = 0, w_eff = 0, Z0_0 = 0;
};
