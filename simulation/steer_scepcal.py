"""ddsim steering for MAIA with the SCEPCal crystal ECal (k4geo MuColl/MAIA/compact/MAIA_v0_SCEPCal).

Everything is taken from steer_baseline.py (in the same directory); this file only adds what SCEPCal needs:
  - the SCEPCal sensitive-detector action for the SCEPCal_Barrel and SCEPCal_Endcap detectors, which writes
    three collections per readout (SCEPCal_MainBarrel* and SCEPCal_MainEndcap*):
      ...Edep    energy deposits (with MC-truth contributions)
      ...Scounts scintillation photo-electrons, parametrized from edep (stored in the energy field)
      ...Ccounts Cherenkov photo-electrons (stored in the energy field)
  - no energy filter on SCEPCal, so the SD action sees the (zero-edep) Cherenkov photons
  - Cherenkov + optical-photon physics. Only PbWO has a refractive index in this geometry, and the
    SD action kills each photon on its first step, so the CPU overhead is limited to photon creation.

Usage:
  export MUCOLL_GEO=<k4geo>/MuColl/MAIA/compact/MAIA_v0_SCEPCal/MAIA_v0_SCEPCal.xml
  ddsim --steeringFile simulation/steer_scepcal.py --inputFiles gen.edm4hep.root --outputFile sim.edm4hep.root
or, with the particle gun (the baseline gun is isotropic, so fix the direction with theta/phi ranges):
  ddsim --steeringFile simulation/steer_scepcal.py --enableGun --gun.particle e- --gun.energy "10*GeV" \
        --gun.thetaMin "90*deg" --gun.thetaMax "90*deg" --gun.phiMin "0.3*deg" --gun.phiMax "0.3*deg" \
        -N 20 --outputFile sim.edm4hep.root
"""
import os

# ddsim runs this file with SIM bound to the simulation object, whose steeringFile is this file
_baseline = os.path.join(os.path.dirname(os.path.abspath(SIM.steeringFile)), "steer_baseline.py")
exec(compile(open(_baseline).read(), _baseline, "exec"))

# The baseline defaults to inputFiles = ["gen_output.edm4hep.root"], which ddsim cannot clear from the command
# line (--inputFiles needs at least one file), so particle-gun runs would fail. Take the input from
# --inputFiles or --enableGun instead.
SIM.inputFiles = []

# ddsim matches these keys as case-insensitive substrings of the detector names (SCEPCal_Barrel, SCEPCal_Endcap)
SIM.action.mapActions["SCEPCal_"] = "SCEPCal_MainSDAction"
SIM.filter.mapDetFilter["SCEPCal_"] = ""


def setupCerenkov(kernel):
    # Same settings as k4geo/example/SteeringFile_IDEA_o2_v01.py
    from DDG4 import PhysicsList

    seq = kernel.physicsList()
    cerenkov = PhysicsList(kernel, "Geant4CerenkovPhysics/CerenkovPhys")
    cerenkov.MaxNumPhotonsPerStep = 1000
    cerenkov.VerboseLevel = 0
    cerenkov.enableUI()
    seq.adopt(cerenkov)
    ph = PhysicsList(kernel, "Geant4OpticalPhotonPhysics/OpticalGammaPhys")
    ph.addParticleConstructor("G4OpticalPhoton")
    ph.VerboseLevel = 0
    ph.enableUI()
    seq.adopt(ph)
    return None


# SCEPCAL_CERENKOV=0 in the environment skips the optical physics (the *Ccounts collections then stay empty).
# Every Cherenkov photon in PbWO is a Geant4 track, so this is the main extra cost for high-occupancy (BIB) events.
if os.environ.get("SCEPCAL_CERENKOV", "1") != "0":
    SIM.physics.setupUserPhysics(setupCerenkov)
else:
    print("steer_scepcal.py: SCEPCAL_CERENKOV=0, Cherenkov/optical physics NOT enabled")
