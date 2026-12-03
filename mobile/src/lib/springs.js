import { SPRING_MS, springConfig, springEnergyAtSettle } from '../../../common/springs.mjs';

export const SURFACE_SPRING = springConfig('surface');
export const POP_SPRING = springConfig('pop');
export const EXIT_SPRING = { ...springConfig('exit'), energyThreshold: springEnergyAtSettle('exit') };
export { SPRING_MS };
export const SHEET_EXIT_MS = SPRING_MS.exit;
export const UNMOUNT_BUFFER = 40;
