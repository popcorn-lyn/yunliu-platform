<?php
$payload = $inputs ?? [];

function value_or_default($payload, $key, $default) {
    return array_key_exists($key, $payload) ? $payload[$key] : $default;
}

$warnings = value_or_default($payload, 'quality_warnings', []);
$abnormalData = value_or_default($payload, 'abnormal_data', []);
$briefChecks = value_or_default($payload, 'brief_quality_checks', []);
$failedBriefChecks = [];

foreach ($briefChecks as $check) {
    if (($check['status'] ?? '') !== 'pass') {
        $failedBriefChecks[] = $check['check'] ?? 'unknown_check';
    }
}

$dataQualityScore = (float) value_or_default($payload, 'data_quality_score', 0);
$abnormalCount = is_array($abnormalData) ? count($abnormalData) : 0;
$warningCount = is_array($warnings) ? count($warnings) : 0;
$needsHumanReview = $dataQualityScore < 80 || $abnormalCount > 0 || count($failedBriefChecks) > 0;

$result = [
    'analysis_status' => value_or_default($payload, 'analysis_status', value_or_default($payload, 'status', 'unknown')),
    'total_count' => (int) value_or_default($payload, 'total_count', 0),
    'implemented_count' => (int) value_or_default($payload, 'implemented_count', 0),
    'unimplemented_count' => (int) value_or_default($payload, 'unimplemented_count', 0),
    'implementation_rate' => value_or_default($payload, 'implementation_rate', ''),
    'data_quality_score' => $dataQualityScore,
    'warning_count' => $warningCount,
    'abnormal_data_count' => $abnormalCount,
    'brief_review_status' => count($failedBriefChecks) > 0 ? 'revise' : 'pass',
    'failed_brief_checks' => $failedBriefChecks,
    'human_review_required' => $needsHumanReview,
    'summary_text' => sprintf(
        '本次共统计 %d 人，已落实 %d 人，未落实 %d 人，落实率 %s，数据质量分 %.1f。',
        (int) value_or_default($payload, 'total_count', 0),
        (int) value_or_default($payload, 'implemented_count', 0),
        (int) value_or_default($payload, 'unimplemented_count', 0),
        value_or_default($payload, 'implementation_rate', ''),
        $dataQualityScore
    )
];

echo json_encode($result, JSON_UNESCAPED_UNICODE);
