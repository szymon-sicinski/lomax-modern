**The waiting bonus and its level cursor exist as pure functions (BON-B1).** `engine/bonus.py` holds the rules
(the 50th freed lemming sets one pending bonus, a section end takes it, the cursor runs 0…4 and wraps) and the
cursor crosses hand-overs. No level behaves differently: nothing takes the bonus or saves the cursor yet.
