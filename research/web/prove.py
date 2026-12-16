"""Check the one-step recurrence assuming all previous chunks were accepted."""
import subprocess

def prove(contract, required_limit):
    expected = dict(version=1,input='bytes-read',initial=0,order=['update','check','write'])
    if any(contract.get(k)!=v for k,v in expected.items()):
        raise ValueError('unsupported stream model')
    bound,cap=contract['rejectAbove'],contract['maxChunk']
    if not (0<cap<=bound and bound+cap<2**63):
        raise ValueError('outside proof domain')
    # Invariant on entry: the counter plus the remaining budget equals the recipe limit.
    # The empty prefix establishes this by construction. A transition either rejects
    # an over-limit prefix or preserves the invariant after writing the next chunk.
    update={'accumulate':'(+ count chunk)','replace':'chunk'}[contract['update']]
    query=f'''(set-logic QF_LIA)
(declare-const count Int)
(declare-const chunk Int)
(declare-const remaining Int)
(assert (and (>= remaining 0) (= (+ count remaining) {required_limit})))
(assert (and (<= 0 count) (<= count {bound}) (<= 1 chunk) (<= chunk {cap})))
(define-fun actual () Int {update})
(define-fun leftAfter () Int (- remaining chunk))
(define-fun passes () Bool (<= actual {bound}))
(push)
(assert (or (xor passes (>= leftAfter 0))
            (and passes (not (= (+ actual leftAfter) {required_limit})))))
(check-sat)
(pop)
; Could the smallest possible excess pass the check?
(assert (and passes (= leftAfter (- 1))))
(check-sat)
'''
    answer=subprocess.check_output(['z3','-in'],input=query,text=True).splitlines()
    return query,answer
