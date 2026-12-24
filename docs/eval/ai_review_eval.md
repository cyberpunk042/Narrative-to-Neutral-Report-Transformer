# AI finishing gate — evaluation on real narratives

- Narratives: 26 (data/narratives/narratives.yaml)
- Reviewer: gpu-oracle via http://127.0.0.1:8083/v1
- Completion applied: 21/26
- Mean content preservation (applied): 0.950
- Judgment/certainty language: 38 before -> 17 after
- Content-preservation failures (<0.90): 3
- Fact-fidelity problems: 0
- Mean pipeline latency: 11.38s

## Per narrative

| id | chars | applied | preserved | judgment before->after |
|---|---|---|---|---|
| workplace_dispute | 590 | no | 1.000 | 5->5 |
| traffic_stop_mild | 525 | yes | 0.973 | 0->0 |
| neighbour_fence | 529 | no | 1.000 | 0->0 |
| medical_complaint | 638 | yes | 0.979 | 0->0 |
| second_language | 417 | yes | 0.931 | 4->2 |
| arrest_two_officers | 596 | yes | 0.917 | 2->0 |
| witness_statement | 543 | yes | 0.989 | 0->0 |
| landlord | 473 | yes | 0.873 | 4->0 |
| school_incident | 472 | yes | 0.988 | 4->4 |
| online_harassment | 453 | yes | 1.000 | 2->2 |
| car_accident | 526 | yes | 0.976 | 0->0 |
| protest_run_on | 495 | yes | 0.944 | 2->0 |
| borrowed_car | 405 | yes | 0.988 | 5->0 |
| bus_driver | 413 | yes | 0.906 | 3->3 |
| late_return | 408 | yes | 0.944 | 2->1 |
| pharmacy | 391 | yes | 0.983 | 4->0 |
| gym | 394 | yes | 0.989 | 0->0 |
| eviction | 424 | no | 1.000 | 0->0 |
| school_bus | 381 | yes | 0.966 | 0->0 |
| dog_walk | 418 | no | 1.000 | 0->0 |
| market | 563 | yes | 0.938 | 0->0 |
| nursing_home | 430 | no | 1.000 | 0->0 |
| taxi | 384 | yes | 0.896 | 1->0 |
| police_traffic_stop_escalation | 521 | yes | 0.860 | 0->0 |
| workplace_termination | 550 | yes | 0.984 | 0->0 |
| housing_habitability | 517 | yes | 0.917 | 0->0 |

## Preservation failures

- landlord: ratio 0.873, missing e.g. ['below', 'couldn', 'here', 'leaves', 'neutral', 'rendering', 'uses', 'validated', 'word']
- taxi: ratio 0.896, missing e.g. ['marks', 'meant', 'quotation', 'settle', 'word']
- police_traffic_stop_escalation: ratio 0.86, missing e.g. ['below', 'couldn', 'during', 'found', 'here', 'injuries', 'issues', 'leaves', 'marks', 'meant']