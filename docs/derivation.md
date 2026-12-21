# LVR of a Uniswap v3 position

Prices are USDC per ETH. `x` and `y` are the ETH and USDC in the position, and `l` is its liquidity in token units (the pool's integer liquidity × 10⁻¹²).

## Holdings

Inside its range `[Pa, Pb]` a position holds

`x(P) = l (1/√P − 1/√Pb)` and `y(P) = l (√P − √Pa)`,

so its value is `V(P) = P·x + y = l (2√P − P/√Pb − √Pa)`. Below the range it is all ETH, above it all USDC.

Two facts follow:

- `V'(P) = x(P)`: the position gains and loses like the ETH it holds, to first order.
- `V''(P) = x'(P) = −l / (2 P^{3/2})`: it always loses to second order, because it sells ETH as the price rises and buys as it falls.

## The loss rate

Let `dP = σP dW`. By Itô's lemma

`dV = x dP + ½ V'' σ²P² dt = x dP − (l σ² √P / 4) dt`.

A portfolio that holds the same ETH at every moment and trades at the market price earns `x dP`. The difference is LVR:

**`dLVR = L σ² √P / 4 dt`** while the price is in range (`L` here is `l` above), and 0 outside it.

For full range `V = 2l√P`, so the rate is **σ²/8 of the position's value**. This is the result of Milionis, Moallemi, Roughgarden and Zhang (arXiv 2208.06046).

## The measured version

Over an interval from 0 to 1, with holdings set by the pool's own price and values at the market price:

`LVR = x₀(P₁ − P₀) − [(x₁P₁ + y₁) − (x₀P₀ + y₀)] = −[(x₁ − x₀)P₁ + (y₁ − y₀)]`.

The code uses the second form because the large terms have already cancelled.

**Size of one interval.** For a small move with pool price equal to market price, `y₁ − y₀ ≈ −x'(P₁² − P₀²)/2`, which gives `LVR ≈ |x'| (P₁ − P₀)² / 2`. Its mean is `|x'| σ²P² h / 2 = l σ² √P h / 4`, so the interval length `h` does not bias the full-range result. A narrow position that ends an interval outside its range stops losing at the boundary, so it comes out below the formula.

**Timing error.** Suppose the market price we use is `d` seconds older than the information in the pool price `p`. Then

`LVR ≈ |x'| (p₁ − p₀)(p₁₋d − (p₀ + p₁)/2)`, with mean `|x'| σ²P² (h/2 − d)`.

The result is too low by a share `2d/h`. If the market price is newer than the pool's information instead, the extra move is independent of `p₁ − p₀` and the mean is unchanged.

## Fees

Moving the pool price inside one tick step takes an input of `l·Δ√P` USDC or `l·Δ(1/√P)` ETH, and the fee is a fixed share of the input. So along a step the fee per unit of liquidity is proportional to the move in `√P` or `1/√P`. A position whose range covers part of a step earns that part.

## Why fees − LVR is a hedged LP's profit

Short `x₀` ETH at `P₀` and reset the short at every mark. The LP gains `V₁ − V₀`, the short gains `−x₀(P₁ − P₀)`, and the sum is `−LVR`. Adding fees gives `fees − LVR`. A re-centring closes one position and opens another at the market price, so it changes nothing here; its cost is counted separately. Check C4 follows this cash account in separate code.
