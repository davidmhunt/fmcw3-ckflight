#pragma once
// Stub of KiCad's coplanar.h / transline.h: enough for the unmodified docs/references/files/kicad-10.0.5-coplanar.cpp.
#include <cmath>
enum { PHYS_WIDTH_PRM, PHYS_S_PRM, H_PRM, T_PRM, EPSILONR_PRM, TAND_PRM, SIGMA_PRM, FREQUENCY_PRM,
       PHYS_LEN_PRM, SKIN_DEPTH_PRM, LOSS_CONDUCTOR_PRM, LOSS_DIELECTRIC_PRM, ANG_L_PRM, EPSILON_EFF_PRM, Z0_PRM };
enum { TRANSLINE_WARNING, TRANSLINE_ERROR };
struct TRANSLINE {
    double m_parameters[32] = {};
    double unit_prop_delay = 0;
    void Init() {}
    double skin_depth() { return 1.0 / sqrt( M_PI * m_parameters[FREQUENCY_PRM] * 4e-7 * M_PI * m_parameters[SIGMA_PRM] ); }
    double calcUnitPropagationDelay( double er ) { return 1e10 * sqrt( er ) / 299792458.0; }
    bool isSelected( int ) { return true; }
    void minimizeZ0Error1D( double* ) {}
    void setResult( int, double, const char* ) {}
    void setProperty( int, double ) {}
    void setErrorLevel( int, int ) {}
    const char* m_Name;
};
inline double agm( double a, double b ) { for( int i = 0; i < 60; i++ ) { double t = ( a + b ) / 2; b = sqrt( a * b ); a = t; } return a; }
inline double ellipk( double k ) { return M_PI / ( 2 * agm( 1.0, sqrt( 1 - k * k ) ) ); }
struct COPLANAR : TRANSLINE {
    bool backMetal;
    COPLANAR();
    void calcAnalyze();
    void calcSynthesize();
    void showSynthesize();
    void show_results();
    void showAnalyze();
};
struct GROUNDEDCOPLANAR : COPLANAR { GROUNDEDCOPLANAR(); };
