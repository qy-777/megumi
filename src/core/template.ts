/**
 * Two-Tier Freedom ScenarioTemplate Specification
 *
 * - Template Author Tier: full freedom over ScenarioConfig, per-layer penetration,
 *   3-stage Softmax kernels, pluggable utilities, policyPool, AND which knobs/axes
 *   to expose to end users.
 * - End User Tier: only sees the knobs & sweep axes explicitly exposed by the template,
 *   alongside the template's applicableScope, numeric assumptions, and boundaries.
 */

import { ScenarioConfig, ScenarioMeta } from './types.js';

export interface KnobSpec {
  /** Dot-path into ScenarioConfig (supports array indices and penetration.out/base/in) */
  path: string;
  label: string;
  min: number;
  max: number;
  step: number;
  defaultValue: number;
  /** Optional discrete grid values when this knob is selected as a 2D sweep axis */
  sweepValues?: number[];
  description?: string;
}

export interface AssumptionNote {
  parameter: string;
  valueSummary: string;
  realityMeaning: string;
}

export interface ScenarioTemplate {
  id: string;
  name: string;
  /** Explicit scope statement telling the reader: "These conclusions hold ONLY within this scope" */
  applicableScope: string;
  /** Explains the reality meaning of key numeric assumptions */
  assumptions: AssumptionNote[];
  meta: ScenarioMeta;
  /** Freedom explicitly granted by the template author to the end user */
  knobs: KnobSpec[];
  /** Default 2D phase-diagram X and Y axis paths (must match knob paths) */
  defaultAxes: {
    xPath: string;
    yPath: string;
  };
  /** Factory returning a fresh ScenarioConfig */
  buildScenario: () => ScenarioConfig;
}
