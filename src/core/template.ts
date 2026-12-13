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
  /** Unique key / dot-path (or array of dot-paths for linked parameters like symmetric action costs) */
  path: string | string[];
  label: string;
  min: number;
  max: number;
  step: number;
  defaultValue: number;
  /** Optional discrete grid values when this knob is selected as a 2D sweep axis */
  sweepValues?: number[];
  /** Optional custom atomic updater (e.g. complementary populationPool weights) */
  apply?: (scenario: ScenarioConfig, value: number) => void;
  description?: string;
}

export interface AssumptionNote {
  parameter: string;
  valueSummary: string;
  realityMeaning: string;
}

export interface ParticipantSpec {
  /** Who is the focal decision-maker being optimized / evaluated */
  activePlayer: string;
  /** Who are the opponents / background agents and how do they behave */
  opponents: string;
  /** Which dimensions of the general theory are collapsed/disabled in this template */
  collapsedDimensions: string[];
}

export type TemplateDisplayMode = 'focal_policy_phase' | 'group_welfare';

export interface ScenarioTemplate {
  id: string;
  shortLabel: string;
  name: string;
  /** Template declares how to display sweep results (individual policy phase vs group welfare) */
  displayMode?: TemplateDisplayMode;
  /** Explains WHY the global horizonT and environment baseKernel are configured this way */
  envRationale?: string;
  /** Clear, grounded description of the real-world occasion/scenario */
  sceneContext: string;
  /** Core takeaway conclusion shown upfront alongside the refuted wrong attribution */
  coreConclusion: string;
  /** Explicit game-setup: who is playing, who is background, what theory dimensions are collapsed */
  participants: ParticipantSpec;
  /** Explicit scope statement telling the reader: "These conclusions hold ONLY within this scope" */
  applicableScope: string;
  /** Explains the reality meaning of ALL exposed knobs and key fixed numeric assumptions */
  assumptions: AssumptionNote[];
  /** Plain-language explanation of when this template's conclusions become invalid */
  limitations: string[];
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
