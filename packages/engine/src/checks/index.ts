/**
 * Built-in conformance checks. Importing this module side-effect registers
 * every check below into the shared check registry, so consumers of
 * @iwc/engine pick them up automatically when they import runAssessment.
 *
 * Tests that need an empty registry can call `clearCheckRegistry()` from
 * ../registry between cases.
 */

import { registerCheck } from '../registry';
import { CB_ADES_CONTROL_IDS, serviceCheck } from './cb-ades';
import { check as check_5_1_01, controlId as id_5_1_01 } from './eaa-5-1-01';
import { check as check_5_2_1_2_01, controlId as id_5_2_1_2_01 } from './eaa-5-2-1-2-01';
import { check as check_5_2_1_2_03, controlId as id_5_2_1_2_03 } from './eaa-5-2-1-2-03';
import { check as check_5_2_4_1_03, controlId as id_5_2_4_1_03 } from './eaa-5-2-4-1-03';
import { check as check_5_2_7_1_01, controlId as id_5_2_7_1_01 } from './eaa-5-2-7-1-01';
import { check as check_5_2_7_1_03, controlId as id_5_2_7_1_03 } from './eaa-5-2-7-1-03';
import { check as check_5_2_10_1_03, controlId as id_5_2_10_1_03 } from './eaa-5-2-10-1-03';
import { check as check_5_2_10_1_04, controlId as id_5_2_10_1_04 } from './eaa-5-2-10-1-04';
import { check as check_5_2_10_1_06, controlId as id_5_2_10_1_06 } from './eaa-5-2-10-1-06';
import { check as check_5_2_10_1_08, controlId as id_5_2_10_1_08 } from './eaa-5-2-10-1-08';
import { check as check_5_2_10_1_09, controlId as id_5_2_10_1_09 } from './eaa-5-2-10-1-09';
import { check as check_5_2_10_1_10, controlId as id_5_2_10_1_10 } from './eaa-5-2-10-1-10';
import { check as check_5_2_10_1_11, controlId as id_5_2_10_1_11 } from './eaa-5-2-10-1-11';
import { check as check_5_5_01, controlId as id_5_5_01 } from './eaa-5-5-01';
import { check as check_5_5_02, controlId as id_5_5_02 } from './eaa-5-5-02';
import { check as check_5_5_04, controlId as id_5_5_04 } from './eaa-5-5-04';
import { check as check_5_5_05, controlId as id_5_5_05 } from './eaa-5-5-05';
import { check as check_4_2_11_1_03, controlId as id_4_2_11_1_03 } from './eaa-4-2-11-1-03';
import { check as check_5_2_10_2_01, controlId as id_5_2_10_2_01 } from './eaa-5-2-10-2-01';
import { check as check_5_4_1_1_01, controlId as id_5_4_1_1_01 } from './eaa-5-4-1-1-01';
import { check as check_5_4_1_2_01, controlId as id_5_4_1_2_01 } from './eaa-5-4-1-2-01';
import { check as check_5_4_1_3_01, controlId as id_5_4_1_3_01 } from './eaa-5-4-1-3-01';
import { check as check_5_4_1_3_02, controlId as id_5_4_1_3_02 } from './eaa-5-4-1-3-02';
import { check as check_5_4_1_4_01, controlId as id_5_4_1_4_01 } from './eaa-5-4-1-4-01';
import { check as check_5_4_1_5_01, controlId as id_5_4_1_5_01 } from './eaa-5-4-1-5-01';
import { check as check_5_4_1_5_02, controlId as id_5_4_1_5_02 } from './eaa-5-4-1-5-02';
import { check as check_5_2_7_2_05, controlId as id_5_2_7_2_05 } from './eaa-5-2-7-2-05';
import { check as check_5_2_7_2_06, controlId as id_5_2_7_2_06 } from './eaa-5-2-7-2-06';
import { check as check_5_2_8_2_05, controlId as id_5_2_8_2_05 } from './eaa-5-2-8-2-05';
import { check as check_5_2_12_02, controlId as id_5_2_12_02 } from './eaa-5-2-12-02';
import { check as check_5_3_03, controlId as id_5_3_03 } from './eaa-5-3-03';
import { check as check_5_3_04, controlId as id_5_3_04 } from './eaa-5-3-04';
import { check as check_5_3_05, controlId as id_5_3_05 } from './eaa-5-3-05';
import { check as check_5_3_06, controlId as id_5_3_06 } from './eaa-5-3-06';
import { check as check_5_3_07, controlId as id_5_3_07 } from './eaa-5-3-07';
import { check as check_5_2_5_1_01, controlId as id_5_2_5_1_01 } from './eaa-5-2-5-1-01';
import { check as check_5_2_5_2_02, controlId as id_5_2_5_2_02 } from './eaa-5-2-5-2-02';
import { check as check_5_2_6_01, controlId as id_5_2_6_01 } from './eaa-5-2-6-01';
import { check as check_5_2_8_1_01, controlId as id_5_2_8_1_01 } from './eaa-5-2-8-1-01';
import { check as check_5_5_06, controlId as id_5_5_06 } from './eaa-5-5-06';
import { check as check_5_2_7_2_02, controlId as id_5_2_7_2_02 } from './eaa-5-2-7-2-02';
import { check as check_5_2_7_2_04, controlId as id_5_2_7_2_04 } from './eaa-5-2-7-2-04';
import { check as check_5_2_10_1_05, controlId as id_5_2_10_1_05 } from './eaa-5-2-10-1-05';
import { check as check_5_2_10_1_07, controlId as id_5_2_10_1_07 } from './eaa-5-2-10-1-07';
import { check as check_5_4_1_4_02, controlId as id_5_4_1_4_02 } from './eaa-5-4-1-4-02';
import { check as check_5_2_5_3_02, controlId as id_5_2_5_3_02 } from './eaa-5-2-5-3-02';
import { check as check_5_2_4_1_01, controlId as id_5_2_4_1_01 } from './eaa-5-2-4-1-01';
import { check as check_5_2_7_1_02, controlId as id_5_2_7_1_02 } from './eaa-5-2-7-1-02';
import { check as check_5_2_7_1_04, controlId as id_5_2_7_1_04 } from './eaa-5-2-7-1-04';
import { check as check_5_3_01, controlId as id_5_3_01 } from './eaa-5-3-01';
import { check as check_qeaa_5_2_5_5_01, controlId as id_qeaa_5_2_5_5_01 } from './qeaa-5-2-5-5-01';
import { check as check_pub_5_2_4_3_02, controlId as id_pub_5_2_4_3_02 } from './pub-eaa-5-2-4-3-02';
import { check as check_pub_5_2_4_3_03, controlId as id_pub_5_2_4_3_03 } from './pub-eaa-5-2-4-3-03';
import { check as check_pub_5_2_4_3_04, controlId as id_pub_5_2_4_3_04 } from './pub-eaa-5-2-4-3-04';

// ─── §6 mdoc checks ─────────────────────────────────────────────────────
import { check as check_eaa_6_1_01, controlId as id_eaa_6_1_01 } from './eaa-6-1-01';
import { check as check_eaa_6_1_02, controlId as id_eaa_6_1_02 } from './eaa-6-1-02';
import { check as check_eaa_6_1_03, controlId as id_eaa_6_1_03 } from './eaa-6-1-03';
import { check as check_eaa_6_1_04, controlId as id_eaa_6_1_04 } from './eaa-6-1-04';
import { check as check_eaa_6_1_05, controlId as id_eaa_6_1_05 } from './eaa-6-1-05';
import { check as check_eaa_6_1_06, controlId as id_eaa_6_1_06 } from './eaa-6-1-06';
import { check as check_eaa_6_1_07, controlId as id_eaa_6_1_07 } from './eaa-6-1-07';
import { check as check_eaa_6_1_08, controlId as id_eaa_6_1_08 } from './eaa-6-1-08';
import { check as check_eaa_6_2_2_1_01, controlId as id_eaa_6_2_2_1_01 } from './eaa-6-2-2-1-01';
import { check as check_eaa_6_2_2_1_02, controlId as id_eaa_6_2_2_1_02 } from './eaa-6-2-2-1-02';
import { check as check_eaa_6_2_2_1_03, controlId as id_eaa_6_2_2_1_03 } from './eaa-6-2-2-1-03';
import { check as check_qeaa_6_2_2_2_01, controlId as id_qeaa_6_2_2_2_01 } from './qeaa-6-2-2-2-01';
import { check as check_qeaa_6_2_2_2_02, controlId as id_qeaa_6_2_2_2_02 } from './qeaa-6-2-2-2-02';
import { check as check_pub_6_2_2_3_01, controlId as id_pub_6_2_2_3_01 } from './pub-eaa-6-2-2-3-01';
import { check as check_pub_6_2_2_3_02, controlId as id_pub_6_2_2_3_02 } from './pub-eaa-6-2-2-3-02';
import { check as check_eaa_6_2_3_01, controlId as id_eaa_6_2_3_01 } from './eaa-6-2-3-01';
import { check as check_eaa_6_2_3_02, controlId as id_eaa_6_2_3_02 } from './eaa-6-2-3-02';
import { check as check_eaa_6_2_3_03, controlId as id_eaa_6_2_3_03 } from './eaa-6-2-3-03';
import { check as check_eaa_6_2_3_04, controlId as id_eaa_6_2_3_04 } from './eaa-6-2-3-04';
import { check as check_eaa_6_2_4_1_01, controlId as id_eaa_6_2_4_1_01 } from './eaa-6-2-4-1-01';
import { check as check_eaa_6_2_4_1_02, controlId as id_eaa_6_2_4_1_02 } from './eaa-6-2-4-1-02';
import { check as check_eaa_6_2_4_1_03, controlId as id_eaa_6_2_4_1_03 } from './eaa-6-2-4-1-03';
import { check as check_eaa_6_2_4_1_04, controlId as id_eaa_6_2_4_1_04 } from './eaa-6-2-4-1-04';
import { check as check_eaa_6_2_4_1_05, controlId as id_eaa_6_2_4_1_05 } from './eaa-6-2-4-1-05';
import { check as check_eaa_6_2_4_1_06, controlId as id_eaa_6_2_4_1_06 } from './eaa-6-2-4-1-06';
import { check as check_eaa_6_2_4_1_07, controlId as id_eaa_6_2_4_1_07 } from './eaa-6-2-4-1-07';
import { check as check_eaa_6_2_4_1_08, controlId as id_eaa_6_2_4_1_08 } from './eaa-6-2-4-1-08';
import { check as check_eaa_6_2_4_1_09, controlId as id_eaa_6_2_4_1_09 } from './eaa-6-2-4-1-09';
import { check as check_eaa_6_2_4_1_10, controlId as id_eaa_6_2_4_1_10 } from './eaa-6-2-4-1-10';
import { check as check_eaa_6_2_4_1_11, controlId as id_eaa_6_2_4_1_11 } from './eaa-6-2-4-1-11';
import { check as check_eaa_6_2_4_1_12, controlId as id_eaa_6_2_4_1_12 } from './eaa-6-2-4-1-12';
import { check as check_eaa_6_2_4_1_13, controlId as id_eaa_6_2_4_1_13 } from './eaa-6-2-4-1-13';
import { check as check_qeaa_6_2_4_2_01, controlId as id_qeaa_6_2_4_2_01 } from './qeaa-6-2-4-2-01';
import { check as check_qeaa_6_2_4_2_02, controlId as id_qeaa_6_2_4_2_02 } from './qeaa-6-2-4-2-02';
import { check as check_pub_6_2_4_3_01, controlId as id_pub_6_2_4_3_01 } from './pub-eaa-6-2-4-3-01';
import { check as check_pub_6_2_4_3_02, controlId as id_pub_6_2_4_3_02 } from './pub-eaa-6-2-4-3-02';

// §6 mdoc checks: §6.2.5-§6.2.9 (Phase 7 Prompt 5)
import { check as check_eaa_6_2_5_1_01, controlId as id_eaa_6_2_5_1_01 } from './eaa-6-2-5-1-01';
import { check as check_eaa_6_2_5_1_02, controlId as id_eaa_6_2_5_1_02 } from './eaa-6-2-5-1-02';
import { check as check_eaa_6_2_5_1_03, controlId as id_eaa_6_2_5_1_03 } from './eaa-6-2-5-1-03';
import { check as check_eaa_6_2_5_1_04, controlId as id_eaa_6_2_5_1_04 } from './eaa-6-2-5-1-04';
import { check as check_eaa_6_2_5_1_05, controlId as id_eaa_6_2_5_1_05 } from './eaa-6-2-5-1-05';
import { check as check_eaa_6_2_5_2_01, controlId as id_eaa_6_2_5_2_01 } from './eaa-6-2-5-2-01';
import { check as check_eaa_6_2_5_3_01, controlId as id_eaa_6_2_5_3_01 } from './eaa-6-2-5-3-01';
import { check as check_eaa_6_2_5_3_02, controlId as id_eaa_6_2_5_3_02 } from './eaa-6-2-5-3-02';
import { check as check_eaa_6_2_5_3_03, controlId as id_eaa_6_2_5_3_03 } from './eaa-6-2-5-3-03';
import { check as check_eaa_6_2_5_4_01, controlId as id_eaa_6_2_5_4_01 } from './eaa-6-2-5-4-01';
import { check as check_eaa_6_2_5_4_02, controlId as id_eaa_6_2_5_4_02 } from './eaa-6-2-5-4-02';
import { check as check_qeaa_6_2_5_5_01, controlId as id_qeaa_6_2_5_5_01 } from './qeaa-6-2-5-5-01';
import { check as check_pub_6_2_5_6_01, controlId as id_pub_6_2_5_6_01 } from './pub-eaa-6-2-5-6-01';
import { check as check_eaa_6_2_6_01, controlId as id_eaa_6_2_6_01 } from './eaa-6-2-6-01';
import { check as check_eaa_6_2_6_02, controlId as id_eaa_6_2_6_02 } from './eaa-6-2-6-02';
import { check as check_eaa_6_2_6_03, controlId as id_eaa_6_2_6_03 } from './eaa-6-2-6-03';
import { check as check_eaa_6_2_6_04, controlId as id_eaa_6_2_6_04 } from './eaa-6-2-6-04';
import { check as check_eaa_6_2_7_1_01, controlId as id_eaa_6_2_7_1_01 } from './eaa-6-2-7-1-01';
import { check as check_eaa_6_2_7_1_02, controlId as id_eaa_6_2_7_1_02 } from './eaa-6-2-7-1-02';
import { check as check_eaa_6_2_7_1_03, controlId as id_eaa_6_2_7_1_03 } from './eaa-6-2-7-1-03';
import { check as check_eaa_6_2_7_1_04, controlId as id_eaa_6_2_7_1_04 } from './eaa-6-2-7-1-04';
import { check as check_eaa_6_2_7_1_05, controlId as id_eaa_6_2_7_1_05 } from './eaa-6-2-7-1-05';
import { check as check_eaa_6_2_7_2_01, controlId as id_eaa_6_2_7_2_01 } from './eaa-6-2-7-2-01';
import { check as check_eaa_6_2_7_2_02, controlId as id_eaa_6_2_7_2_02 } from './eaa-6-2-7-2-02';
import { check as check_eaa_6_2_7_2_03, controlId as id_eaa_6_2_7_2_03 } from './eaa-6-2-7-2-03';
import { check as check_eaa_6_2_8_1_01, controlId as id_eaa_6_2_8_1_01 } from './eaa-6-2-8-1-01';
import { check as check_eaa_6_2_8_2_01, controlId as id_eaa_6_2_8_2_01 } from './eaa-6-2-8-2-01';
import { check as check_eaa_6_2_8_2_02, controlId as id_eaa_6_2_8_2_02 } from './eaa-6-2-8-2-02';
import { check as check_eaa_6_2_8_2_03, controlId as id_eaa_6_2_8_2_03 } from './eaa-6-2-8-2-03';
import { check as check_eaa_6_2_8_2_04, controlId as id_eaa_6_2_8_2_04 } from './eaa-6-2-8-2-04';
import { check as check_eaa_6_2_8_2_05, controlId as id_eaa_6_2_8_2_05 } from './eaa-6-2-8-2-05';
import { check as check_eaa_6_2_9_01, controlId as id_eaa_6_2_9_01 } from './eaa-6-2-9-01';

// §6.2.10-§6.6 mdoc checks (Phase 7 Prompt 6)
import { check as check_eaa_6_2_10_1_01, controlId as id_eaa_6_2_10_1_01 } from './eaa-6-2-10-1-01';
import { check as check_eaa_6_2_10_1_02, controlId as id_eaa_6_2_10_1_02 } from './eaa-6-2-10-1-02';
import { check as check_eaa_6_2_10_1_03, controlId as id_eaa_6_2_10_1_03 } from './eaa-6-2-10-1-03';
import { check as check_eaa_6_2_10_1_04, controlId as id_eaa_6_2_10_1_04 } from './eaa-6-2-10-1-04';
import { check as check_eaa_6_2_10_1_06, controlId as id_eaa_6_2_10_1_06 } from './eaa-6-2-10-1-06';
import { check as check_eaa_6_2_10_1_08, controlId as id_eaa_6_2_10_1_08 } from './eaa-6-2-10-1-08';
import { check as check_eaa_6_2_10_1_10, controlId as id_eaa_6_2_10_1_10 } from './eaa-6-2-10-1-10';
import { check as check_eaa_6_2_10_2_01, controlId as id_eaa_6_2_10_2_01 } from './eaa-6-2-10-2-01';
import { check as check_qeaa_6_2_10_2_01, controlId as id_qeaa_6_2_10_2_01 } from './qeaa-6-2-10-2-01';
import { check as check_pub_6_2_10_3_01, controlId as id_pub_6_2_10_3_01 } from './pub-eaa-6-2-10-3-01';
import { check as check_eaa_6_2_11_01, controlId as id_eaa_6_2_11_01 } from './eaa-6-2-11-01';
import { check as check_eaa_6_2_12_01, controlId as id_eaa_6_2_12_01 } from './eaa-6-2-12-01';
import { check as check_eaa_6_2_12_02, controlId as id_eaa_6_2_12_02 } from './eaa-6-2-12-02';
import { check as check_eaa_6_2_12_03, controlId as id_eaa_6_2_12_03 } from './eaa-6-2-12-03';
import { check as check_eaa_6_2_12_04, controlId as id_eaa_6_2_12_04 } from './eaa-6-2-12-04';
import { check as check_eaa_6_2_12_05, controlId as id_eaa_6_2_12_05 } from './eaa-6-2-12-05';
import { check as check_eaa_6_3_01, controlId as id_eaa_6_3_01 } from './eaa-6-3-01';
import { check as check_eaa_6_3_02, controlId as id_eaa_6_3_02 } from './eaa-6-3-02';
import { check as check_eaa_6_3_03, controlId as id_eaa_6_3_03 } from './eaa-6-3-03';
import { check as check_eaa_6_3_04, controlId as id_eaa_6_3_04 } from './eaa-6-3-04';
import { check as check_eaa_6_3_05, controlId as id_eaa_6_3_05 } from './eaa-6-3-05';
import { check as check_eaa_6_4_1_2_01, controlId as id_eaa_6_4_1_2_01 } from './eaa-6-4-1-2-01';
import { check as check_eaa_6_4_1_3_01, controlId as id_eaa_6_4_1_3_01 } from './eaa-6-4-1-3-01';
import { check as check_eaa_6_4_1_4_01, controlId as id_eaa_6_4_1_4_01 } from './eaa-6-4-1-4-01';
import { check as check_eaa_6_4_1_4_02, controlId as id_eaa_6_4_1_4_02 } from './eaa-6-4-1-4-02';
import { check as check_eaa_6_4_1_5_01, controlId as id_eaa_6_4_1_5_01 } from './eaa-6-4-1-5-01';
import { check as check_eaa_6_5_01, controlId as id_eaa_6_5_01 } from './eaa-6-5-01';
import { check as check_eaa_6_5_02, controlId as id_eaa_6_5_02 } from './eaa-6-5-02';
import { check as check_eaa_6_6_1_01, controlId as id_eaa_6_6_1_01 } from './eaa-6-6-1-01';
import { check as check_qeaa_6_6_2_01, controlId as id_qeaa_6_6_2_01 } from './qeaa-6-6-2-01';
import { check as check_qeaa_6_6_2_02, controlId as id_qeaa_6_6_2_02 } from './qeaa-6-6-2-02';
import { check as check_qeaa_6_6_2_03, controlId as id_qeaa_6_6_2_03 } from './qeaa-6-6-2-03';
import { check as check_qeaa_6_6_2_04, controlId as id_qeaa_6_6_2_04 } from './qeaa-6-6-2-04';
import { check as check_pub_6_6_3_01, controlId as id_pub_6_6_3_01 } from './pub-eaa-6-6-3-01';
import { check as check_pub_6_6_3_02, controlId as id_pub_6_6_3_02 } from './pub-eaa-6-6-3-02';
import { check as check_pub_6_6_3_03, controlId as id_pub_6_6_3_03 } from './pub-eaa-6-6-3-03';
import { check as check_pub_6_6_3_04, controlId as id_pub_6_6_3_04 } from './pub-eaa-6-6-3-04';

for (const id of CB_ADES_CONTROL_IDS) registerCheck(id, serviceCheck(id));
registerCheck(id_5_1_01, check_5_1_01);
registerCheck(id_5_2_1_2_01, check_5_2_1_2_01);
registerCheck(id_5_2_1_2_03, check_5_2_1_2_03);
registerCheck(id_5_2_4_1_03, check_5_2_4_1_03);
registerCheck(id_5_2_7_1_01, check_5_2_7_1_01);
registerCheck(id_5_2_7_1_03, check_5_2_7_1_03);
registerCheck(id_5_2_10_1_03, check_5_2_10_1_03);
registerCheck(id_5_2_10_1_04, check_5_2_10_1_04);
registerCheck(id_5_2_10_1_06, check_5_2_10_1_06);
registerCheck(id_5_2_10_1_08, check_5_2_10_1_08);
registerCheck(id_5_2_10_1_09, check_5_2_10_1_09);
registerCheck(id_5_2_10_1_10, check_5_2_10_1_10);
registerCheck(id_5_2_10_1_11, check_5_2_10_1_11);
registerCheck(id_5_5_01, check_5_5_01);
registerCheck(id_5_5_02, check_5_5_02);
registerCheck(id_5_5_04, check_5_5_04);
registerCheck(id_5_5_05, check_5_5_05);
registerCheck(id_4_2_11_1_03, check_4_2_11_1_03);
registerCheck(id_5_2_10_2_01, check_5_2_10_2_01);
registerCheck(id_5_4_1_1_01, check_5_4_1_1_01);
registerCheck(id_5_4_1_2_01, check_5_4_1_2_01);
registerCheck(id_5_4_1_3_01, check_5_4_1_3_01);
registerCheck(id_5_4_1_3_02, check_5_4_1_3_02);
registerCheck(id_5_4_1_4_01, check_5_4_1_4_01);
registerCheck(id_5_4_1_5_01, check_5_4_1_5_01);
registerCheck(id_5_4_1_5_02, check_5_4_1_5_02);
registerCheck(id_5_2_7_2_05, check_5_2_7_2_05);
registerCheck(id_5_2_7_2_06, check_5_2_7_2_06);
registerCheck(id_5_2_8_2_05, check_5_2_8_2_05);
registerCheck(id_5_2_12_02, check_5_2_12_02);
registerCheck(id_5_3_03, check_5_3_03);
registerCheck(id_5_3_04, check_5_3_04);
registerCheck(id_5_3_05, check_5_3_05);
registerCheck(id_5_3_06, check_5_3_06);
registerCheck(id_5_3_07, check_5_3_07);
registerCheck(id_5_2_5_1_01, check_5_2_5_1_01);
registerCheck(id_5_2_5_2_02, check_5_2_5_2_02);
registerCheck(id_5_2_6_01, check_5_2_6_01);
registerCheck(id_5_2_8_1_01, check_5_2_8_1_01);
registerCheck(id_5_5_06, check_5_5_06);
registerCheck(id_5_2_7_2_02, check_5_2_7_2_02);
registerCheck(id_5_2_7_2_04, check_5_2_7_2_04);
registerCheck(id_5_2_10_1_05, check_5_2_10_1_05);
registerCheck(id_5_2_10_1_07, check_5_2_10_1_07);
registerCheck(id_5_4_1_4_02, check_5_4_1_4_02);
registerCheck(id_5_2_5_3_02, check_5_2_5_3_02);
registerCheck(id_5_2_4_1_01, check_5_2_4_1_01);
registerCheck(id_5_2_7_1_02, check_5_2_7_1_02);
registerCheck(id_5_2_7_1_04, check_5_2_7_1_04);
registerCheck(id_5_3_01, check_5_3_01);
registerCheck(id_qeaa_5_2_5_5_01, check_qeaa_5_2_5_5_01);
registerCheck(id_pub_5_2_4_3_02, check_pub_5_2_4_3_02);
registerCheck(id_pub_5_2_4_3_03, check_pub_5_2_4_3_03);
registerCheck(id_pub_5_2_4_3_04, check_pub_5_2_4_3_04);

// §6 mdoc registrations
registerCheck(id_eaa_6_1_01, check_eaa_6_1_01);
registerCheck(id_eaa_6_1_02, check_eaa_6_1_02);
registerCheck(id_eaa_6_1_03, check_eaa_6_1_03);
registerCheck(id_eaa_6_1_04, check_eaa_6_1_04);
registerCheck(id_eaa_6_1_05, check_eaa_6_1_05);
registerCheck(id_eaa_6_1_06, check_eaa_6_1_06);
registerCheck(id_eaa_6_1_07, check_eaa_6_1_07);
registerCheck(id_eaa_6_1_08, check_eaa_6_1_08);
registerCheck(id_eaa_6_2_2_1_01, check_eaa_6_2_2_1_01);
registerCheck(id_eaa_6_2_2_1_02, check_eaa_6_2_2_1_02);
registerCheck(id_eaa_6_2_2_1_03, check_eaa_6_2_2_1_03);
registerCheck(id_qeaa_6_2_2_2_01, check_qeaa_6_2_2_2_01);
registerCheck(id_qeaa_6_2_2_2_02, check_qeaa_6_2_2_2_02);
registerCheck(id_pub_6_2_2_3_01, check_pub_6_2_2_3_01);
registerCheck(id_pub_6_2_2_3_02, check_pub_6_2_2_3_02);
registerCheck(id_eaa_6_2_3_01, check_eaa_6_2_3_01);
registerCheck(id_eaa_6_2_3_02, check_eaa_6_2_3_02);
registerCheck(id_eaa_6_2_3_03, check_eaa_6_2_3_03);
registerCheck(id_eaa_6_2_3_04, check_eaa_6_2_3_04);
registerCheck(id_eaa_6_2_4_1_01, check_eaa_6_2_4_1_01);
registerCheck(id_eaa_6_2_4_1_02, check_eaa_6_2_4_1_02);
registerCheck(id_eaa_6_2_4_1_03, check_eaa_6_2_4_1_03);
registerCheck(id_eaa_6_2_4_1_04, check_eaa_6_2_4_1_04);
registerCheck(id_eaa_6_2_4_1_05, check_eaa_6_2_4_1_05);
registerCheck(id_eaa_6_2_4_1_06, check_eaa_6_2_4_1_06);
registerCheck(id_eaa_6_2_4_1_07, check_eaa_6_2_4_1_07);
registerCheck(id_eaa_6_2_4_1_08, check_eaa_6_2_4_1_08);
registerCheck(id_eaa_6_2_4_1_09, check_eaa_6_2_4_1_09);
registerCheck(id_eaa_6_2_4_1_10, check_eaa_6_2_4_1_10);
registerCheck(id_eaa_6_2_4_1_11, check_eaa_6_2_4_1_11);
registerCheck(id_eaa_6_2_4_1_12, check_eaa_6_2_4_1_12);
registerCheck(id_eaa_6_2_4_1_13, check_eaa_6_2_4_1_13);
registerCheck(id_qeaa_6_2_4_2_01, check_qeaa_6_2_4_2_01);
registerCheck(id_qeaa_6_2_4_2_02, check_qeaa_6_2_4_2_02);
registerCheck(id_pub_6_2_4_3_01, check_pub_6_2_4_3_01);
registerCheck(id_pub_6_2_4_3_02, check_pub_6_2_4_3_02);
registerCheck(id_eaa_6_2_5_1_01, check_eaa_6_2_5_1_01);
registerCheck(id_eaa_6_2_5_1_02, check_eaa_6_2_5_1_02);
registerCheck(id_eaa_6_2_5_1_03, check_eaa_6_2_5_1_03);
registerCheck(id_eaa_6_2_5_1_04, check_eaa_6_2_5_1_04);
registerCheck(id_eaa_6_2_5_1_05, check_eaa_6_2_5_1_05);
registerCheck(id_eaa_6_2_5_2_01, check_eaa_6_2_5_2_01);
registerCheck(id_eaa_6_2_5_3_01, check_eaa_6_2_5_3_01);
registerCheck(id_eaa_6_2_5_3_02, check_eaa_6_2_5_3_02);
registerCheck(id_eaa_6_2_5_3_03, check_eaa_6_2_5_3_03);
registerCheck(id_eaa_6_2_5_4_01, check_eaa_6_2_5_4_01);
registerCheck(id_eaa_6_2_5_4_02, check_eaa_6_2_5_4_02);
registerCheck(id_qeaa_6_2_5_5_01, check_qeaa_6_2_5_5_01);
registerCheck(id_pub_6_2_5_6_01, check_pub_6_2_5_6_01);
registerCheck(id_eaa_6_2_6_01, check_eaa_6_2_6_01);
registerCheck(id_eaa_6_2_6_02, check_eaa_6_2_6_02);
registerCheck(id_eaa_6_2_6_03, check_eaa_6_2_6_03);
registerCheck(id_eaa_6_2_6_04, check_eaa_6_2_6_04);
registerCheck(id_eaa_6_2_7_1_01, check_eaa_6_2_7_1_01);
registerCheck(id_eaa_6_2_7_1_02, check_eaa_6_2_7_1_02);
registerCheck(id_eaa_6_2_7_1_03, check_eaa_6_2_7_1_03);
registerCheck(id_eaa_6_2_7_1_04, check_eaa_6_2_7_1_04);
registerCheck(id_eaa_6_2_7_1_05, check_eaa_6_2_7_1_05);
registerCheck(id_eaa_6_2_7_2_01, check_eaa_6_2_7_2_01);
registerCheck(id_eaa_6_2_7_2_02, check_eaa_6_2_7_2_02);
registerCheck(id_eaa_6_2_7_2_03, check_eaa_6_2_7_2_03);
registerCheck(id_eaa_6_2_8_1_01, check_eaa_6_2_8_1_01);
registerCheck(id_eaa_6_2_8_2_01, check_eaa_6_2_8_2_01);
registerCheck(id_eaa_6_2_8_2_02, check_eaa_6_2_8_2_02);
registerCheck(id_eaa_6_2_8_2_03, check_eaa_6_2_8_2_03);
registerCheck(id_eaa_6_2_8_2_04, check_eaa_6_2_8_2_04);
registerCheck(id_eaa_6_2_8_2_05, check_eaa_6_2_8_2_05);
registerCheck(id_eaa_6_2_9_01, check_eaa_6_2_9_01);
registerCheck(id_eaa_6_2_10_1_01, check_eaa_6_2_10_1_01);
registerCheck(id_eaa_6_2_10_1_02, check_eaa_6_2_10_1_02);
registerCheck(id_eaa_6_2_10_1_03, check_eaa_6_2_10_1_03);
registerCheck(id_eaa_6_2_10_1_04, check_eaa_6_2_10_1_04);
registerCheck(id_eaa_6_2_10_1_06, check_eaa_6_2_10_1_06);
registerCheck(id_eaa_6_2_10_1_08, check_eaa_6_2_10_1_08);
registerCheck(id_eaa_6_2_10_1_10, check_eaa_6_2_10_1_10);
registerCheck(id_eaa_6_2_10_2_01, check_eaa_6_2_10_2_01);
registerCheck(id_qeaa_6_2_10_2_01, check_qeaa_6_2_10_2_01);
registerCheck(id_pub_6_2_10_3_01, check_pub_6_2_10_3_01);
registerCheck(id_eaa_6_2_11_01, check_eaa_6_2_11_01);
registerCheck(id_eaa_6_2_12_01, check_eaa_6_2_12_01);
registerCheck(id_eaa_6_2_12_02, check_eaa_6_2_12_02);
registerCheck(id_eaa_6_2_12_03, check_eaa_6_2_12_03);
registerCheck(id_eaa_6_2_12_04, check_eaa_6_2_12_04);
registerCheck(id_eaa_6_2_12_05, check_eaa_6_2_12_05);
registerCheck(id_eaa_6_3_01, check_eaa_6_3_01);
registerCheck(id_eaa_6_3_02, check_eaa_6_3_02);
registerCheck(id_eaa_6_3_03, check_eaa_6_3_03);
registerCheck(id_eaa_6_3_04, check_eaa_6_3_04);
registerCheck(id_eaa_6_3_05, check_eaa_6_3_05);
registerCheck(id_eaa_6_4_1_2_01, check_eaa_6_4_1_2_01);
registerCheck(id_eaa_6_4_1_3_01, check_eaa_6_4_1_3_01);
registerCheck(id_eaa_6_4_1_4_01, check_eaa_6_4_1_4_01);
registerCheck(id_eaa_6_4_1_4_02, check_eaa_6_4_1_4_02);
registerCheck(id_eaa_6_4_1_5_01, check_eaa_6_4_1_5_01);
registerCheck(id_eaa_6_5_01, check_eaa_6_5_01);
registerCheck(id_eaa_6_5_02, check_eaa_6_5_02);
registerCheck(id_eaa_6_6_1_01, check_eaa_6_6_1_01);
registerCheck(id_qeaa_6_6_2_01, check_qeaa_6_6_2_01);
registerCheck(id_qeaa_6_6_2_02, check_qeaa_6_6_2_02);
registerCheck(id_qeaa_6_6_2_03, check_qeaa_6_6_2_03);
registerCheck(id_qeaa_6_6_2_04, check_qeaa_6_6_2_04);
registerCheck(id_pub_6_6_3_01, check_pub_6_6_3_01);
registerCheck(id_pub_6_6_3_02, check_pub_6_6_3_02);
registerCheck(id_pub_6_6_3_03, check_pub_6_6_3_03);
registerCheck(id_pub_6_6_3_04, check_pub_6_6_3_04);

/** Useful for introspection and tests. */
export const BUILTIN_CHECK_IDS: readonly string[] = [
  id_5_1_01,
  id_5_2_1_2_01,
  id_5_2_1_2_03,
  id_5_2_4_1_03,
  id_5_2_7_1_01,
  id_5_2_7_1_03,
  id_5_2_10_1_03,
  id_5_2_10_1_04,
  id_5_2_10_1_06,
  id_5_2_10_1_08,
  id_5_2_10_1_09,
  id_5_2_10_1_10,
  id_5_2_10_1_11,
  id_5_5_01,
  id_5_5_02,
  id_5_5_04,
  id_5_5_05,
  id_4_2_11_1_03,
  id_5_2_10_2_01,
  id_5_4_1_1_01,
  id_5_4_1_2_01,
  id_5_4_1_3_01,
  id_5_4_1_3_02,
  id_5_4_1_4_01,
  id_5_4_1_5_01,
  id_5_4_1_5_02,
  id_5_2_7_2_05,
  id_5_2_7_2_06,
  id_5_2_8_2_05,
  id_5_2_12_02,
  id_5_3_03,
  id_5_3_04,
  id_5_3_05,
  id_5_3_06,
  id_5_3_07,
  id_5_2_5_1_01,
  id_5_2_5_2_02,
  id_5_2_6_01,
  id_5_2_8_1_01,
  id_5_5_06,
  id_5_2_7_2_02,
  id_5_2_7_2_04,
  id_5_2_10_1_05,
  id_5_2_10_1_07,
  id_5_4_1_4_02,
  id_5_2_5_3_02,
  id_5_2_4_1_01,
  id_5_2_7_1_02,
  id_5_2_7_1_04,
  id_5_3_01,
  id_qeaa_5_2_5_5_01,
  id_pub_5_2_4_3_02,
  id_pub_5_2_4_3_03,
  id_pub_5_2_4_3_04,
  // §6 mdoc
  id_eaa_6_1_01,
  id_eaa_6_1_02,
  id_eaa_6_1_03,
  id_eaa_6_1_04,
  id_eaa_6_1_05,
  id_eaa_6_1_06,
  id_eaa_6_1_07,
  id_eaa_6_1_08,
  id_eaa_6_2_2_1_01,
  id_eaa_6_2_2_1_02,
  id_eaa_6_2_2_1_03,
  id_qeaa_6_2_2_2_01,
  id_qeaa_6_2_2_2_02,
  id_pub_6_2_2_3_01,
  id_pub_6_2_2_3_02,
  id_eaa_6_2_3_01,
  id_eaa_6_2_3_02,
  id_eaa_6_2_3_03,
  id_eaa_6_2_3_04,
  id_eaa_6_2_4_1_01,
  id_eaa_6_2_4_1_02,
  id_eaa_6_2_4_1_03,
  id_eaa_6_2_4_1_04,
  id_eaa_6_2_4_1_05,
  id_eaa_6_2_4_1_06,
  id_eaa_6_2_4_1_07,
  id_eaa_6_2_4_1_08,
  id_eaa_6_2_4_1_09,
  id_eaa_6_2_4_1_10,
  id_eaa_6_2_4_1_11,
  id_eaa_6_2_4_1_12,
  id_eaa_6_2_4_1_13,
  id_qeaa_6_2_4_2_01,
  id_qeaa_6_2_4_2_02,
  id_pub_6_2_4_3_01,
  id_pub_6_2_4_3_02,
  id_eaa_6_2_5_1_01,
  id_eaa_6_2_5_1_02,
  id_eaa_6_2_5_1_03,
  id_eaa_6_2_5_1_04,
  id_eaa_6_2_5_1_05,
  id_eaa_6_2_5_2_01,
  id_eaa_6_2_5_3_01,
  id_eaa_6_2_5_3_02,
  id_eaa_6_2_5_3_03,
  id_eaa_6_2_5_4_01,
  id_eaa_6_2_5_4_02,
  id_qeaa_6_2_5_5_01,
  id_pub_6_2_5_6_01,
  id_eaa_6_2_6_01,
  id_eaa_6_2_6_02,
  id_eaa_6_2_6_03,
  id_eaa_6_2_6_04,
  id_eaa_6_2_7_1_01,
  id_eaa_6_2_7_1_02,
  id_eaa_6_2_7_1_03,
  id_eaa_6_2_7_1_04,
  id_eaa_6_2_7_1_05,
  id_eaa_6_2_7_2_01,
  id_eaa_6_2_7_2_02,
  id_eaa_6_2_7_2_03,
  id_eaa_6_2_8_1_01,
  id_eaa_6_2_8_2_01,
  id_eaa_6_2_8_2_02,
  id_eaa_6_2_8_2_03,
  id_eaa_6_2_8_2_04,
  id_eaa_6_2_8_2_05,
  id_eaa_6_2_9_01,
  id_eaa_6_2_10_1_01,
  id_eaa_6_2_10_1_02,
  id_eaa_6_2_10_1_03,
  id_eaa_6_2_10_1_04,
  id_eaa_6_2_10_1_06,
  id_eaa_6_2_10_1_08,
  id_eaa_6_2_10_1_10,
  id_eaa_6_2_10_2_01,
  id_qeaa_6_2_10_2_01,
  id_pub_6_2_10_3_01,
  id_eaa_6_2_11_01,
  id_eaa_6_2_12_01,
  id_eaa_6_2_12_02,
  id_eaa_6_2_12_03,
  id_eaa_6_2_12_04,
  id_eaa_6_2_12_05,
  id_eaa_6_3_01,
  id_eaa_6_3_02,
  id_eaa_6_3_03,
  id_eaa_6_3_04,
  id_eaa_6_3_05,
  id_eaa_6_4_1_2_01,
  id_eaa_6_4_1_3_01,
  id_eaa_6_4_1_4_01,
  id_eaa_6_4_1_4_02,
  id_eaa_6_4_1_5_01,
  id_eaa_6_5_01,
  id_eaa_6_5_02,
  id_eaa_6_6_1_01,
  id_qeaa_6_6_2_01,
  id_qeaa_6_6_2_02,
  id_qeaa_6_6_2_03,
  id_qeaa_6_6_2_04,
  id_pub_6_6_3_01,
  id_pub_6_6_3_02,
  id_pub_6_6_3_03,
  id_pub_6_6_3_04,
  ...CB_ADES_CONTROL_IDS,
];
