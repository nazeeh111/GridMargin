function [V,I] = harbor()
% Two full 3x3 coupled spans, cloud period 1, independent commands [.2 1 1 1].
% Demand-positive RMS phasors. Compare against OpenDSS at the same point.
E = [1000; -500-866.025i; -500+866.025i];
Z = ([310 23 18;23 315 21;18 21 311]+1i*[166 43 39;43 171 42;39 42 168])/1000;
S = [4200+1200i 77700+2700i;7200+1900i 32500+2600i;3300+900i 4800+900i];
V = [E E];
for step=1:80
    J = conj(S./V);
    I = [J(:,1)+J(:,2) J(:,2)];
    W = E - cumsum(Z*I,2);
    err = max(abs(W-V),[],'all');
    V = W;
    if err < 1e-9, break, end
end
assert(err<1e-9 && abs(V(1,2))<950 && abs(I(1,1))>82)
disp(abs(V))
disp(abs(I))
end
