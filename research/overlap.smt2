; Manual model for BoxGeometry.Overlaps, valid PlacedBox inputs.
; Integer sums of Int32 origins and positive Int32 lengths fit C# long.
(set-logic QF_LIA)
(define-fun origin ((p Int)) Bool (and (<= (- 2147483648) p) (<= p 2147483647)))
(define-fun size ((w Int)) Bool (and (> w 0) (<= w 2147483647)))
(define-fun pair ((p Int) (w Int) (q Int) (v Int)) Bool
  (and (origin p) (size w) (origin q) (size v)))
(define-fun test ((p Int) (w Int) (q Int) (v Int)) Bool
  (and (< p (+ q v)) (< q (+ p w))))
; Independent contract: length of the common interval must be positive.
(define-fun shared ((p Int) (w Int) (q Int) (v Int)) Bool
  (> (- (ite (< (+ p w) (+ q v)) (+ p w) (+ q v)) (ite (> p q) p q)) 0))
(declare-const ax Int)
(declare-const ay Int)
(declare-const az Int)
(declare-const aw Int)
(declare-const ad Int)
(declare-const ah Int)
(declare-const bx Int)
(declare-const by Int)
(declare-const bz Int)
(declare-const bw Int)
(declare-const bd Int)
(declare-const bh Int)
(assert (and (pair ax aw bx bw) (pair ay ad by bd) (pair az ah bz bh)))
(define-fun contract () Bool (and (shared ax aw bx bw) (shared ay ad by bd) (shared az ah bz bh)))
(push)
(assert (xor contract (and (test ax aw bx bw) (test ay ad by bd) (test az ah bz bh))))
(check-sat)
(pop)
; Negative control: change the second strict X comparison to inclusive.
(assert (xor contract (and (< ax (+ bx bw)) (<= bx (+ ax aw)) (test ay ad by bd) (test az ah bz bh))))
(check-sat)
(get-value (ax aw bx bw))
