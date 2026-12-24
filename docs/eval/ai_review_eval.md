# AI finishing gate — evaluation on real narratives

- Narratives: 26 (data/narratives/narratives.yaml)
- Reviewer: recorded tape
- Completion applied: 2/26
- Mean content preservation (applied): 0.861
- Judgment/certainty language: 34 before -> 34 after
- Content-preservation failures (<0.90): 2
- Fact-fidelity problems: 0
- Mean pipeline latency: 0.46s

## Per narrative

| id | chars | applied | preserved | judgment before->after |
|---|---|---|---|---|
| workplace_dispute | 590 | no | 1.000 | 5->5 |
| traffic_stop_mild | 525 | no | 1.000 | 0->0 |
| neighbour_fence | 529 | no | 1.000 | 0->0 |
| medical_complaint | 638 | no | 1.000 | 0->0 |
| second_language | 417 | no | 1.000 | 4->4 |
| arrest_two_officers | 596 | no | 1.000 | 2->2 |
| witness_statement | 543 | no | 1.000 | 0->0 |
| landlord | 473 | no | 1.000 | 2->2 |
| school_incident | 472 | no | 1.000 | 3->3 |
| online_harassment | 453 | no | 1.000 | 2->2 |
| car_accident | 526 | no | 1.000 | 0->0 |
| protest_run_on | 495 | yes | 0.856 | 2->2 |
| borrowed_car | 405 | no | 1.000 | 4->4 |
| bus_driver | 413 | no | 1.000 | 3->3 |
| late_return | 408 | no | 1.000 | 2->2 |
| pharmacy | 391 | no | 1.000 | 4->4 |
| gym | 394 | no | 1.000 | 0->0 |
| eviction | 424 | no | 1.000 | 0->0 |
| school_bus | 381 | yes | 0.867 | 0->0 |
| dog_walk | 418 | no | 1.000 | 0->0 |
| market | 563 | no | 1.000 | 0->0 |
| nursing_home | 430 | no | 1.000 | 0->0 |
| taxi | 384 | no | 1.000 | 1->1 |
| police_traffic_stop_escalation | 521 | no | 1.000 | 0->0 |
| workplace_termination | 550 | no | 1.000 | 0->0 |
| housing_habitability | 517 | no | 1.000 | 0->0 |

## Preservation failures

- protest_run_on: ratio 0.856, missing e.g. ['headings', 'likely', 'marks', 'meant', 'neutral', 'puts', 'quotation', 'rendering', 'say', 'settle']
- school_bus: ratio 0.867, missing e.g. ['marks', 'meant', 'our', 'quotation', 'settle', 'word']