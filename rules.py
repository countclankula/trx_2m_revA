import pcbnew
from netclasses import POWER, RF, PA
MM = pcbnew.FromMM
def apply(board):
    ds = board.GetDesignSettings()
    ds.SetCopperLayerCount(4)
    ds.m_TrackMinWidth = MM(0.15)
    ds.m_ViasMinSize = MM(0.5)
    ds.m_MinThroughDrill = MM(0.2)
    ds.m_MinClearance = MM(0.127)
    ds.m_CopperEdgeClearance = MM(0.3)
    
    # net classes
    ns = ds.m_NetSettings
    dflt = ns.GetDefaultNetclass()
    dflt.SetTrackWidth(MM(0.25)); dflt.SetClearance(MM(0.15)); dflt.SetViaDiameter(MM(0.6)); dflt.SetViaDrill(MM(0.3))
    def mk_nc(name, w, clr, via=0.8, drill=0.4):
        nc = pcbnew.NETCLASS(name)
        nc.SetTrackWidth(MM(w)); nc.SetClearance(MM(clr)); nc.SetViaDiameter(MM(via)); nc.SetViaDrill(MM(drill))
        ns.SetNetclass(name, nc)
    mk_nc('POWER', 0.6, 0.2)
    mk_nc('RF', 0.36, 0.25)          # ≈50 Ω microstrip on JLC 4-layer (0.2 mm prepreg to In1)
    mk_nc('PA', 1.0, 0.3, 1.0, 0.5)
    from netclasses import POWER, RF, PA
    
    for n in POWER: ns.SetNetclassPatternAssignment(n, 'POWER')
    for n in RF: ns.SetNetclassPatternAssignment(n, 'RF')
    for n in PA: ns.SetNetclassPatternAssignment(n, 'PA')
