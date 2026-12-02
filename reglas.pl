agotado(ID) :-
    producto(ID, Stock),
    Stock =:= 0.

stock_bajo(ID) :-
    producto(ID, Stock),
    Stock > 0,
    Stock =< 5.

puede_vender(ID, Cantidad) :-
    integer(Cantidad),
    Cantidad > 0,
    producto(ID, Stock),
    Stock >= Cantidad.

stock_normal(ID) :-
    producto(ID, Stock),
    Stock > 5.

necesita_reposicion(ID) :-
    agotado(ID).

necesita_reposicion(ID) :-
    stock_bajo(ID).