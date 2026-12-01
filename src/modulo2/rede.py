"""Camada de rede: sockets UDP. WiFi ou cabo, o código é o mesmo.

Vai oferecer:
- abrir a recepção na porta 5000 (broadcast e unicast), buffer de 4 MB;
- receber() -> (bytes, ip de origem);
- enviar_evento(bytes): 101/1 e 101/2 em broadcast na 5002 (+ unicast extra opcional);
- enviar_para_mu(bytes, idMU, ip): 100/10 na porta 5001 da MU, para o IP de origem;
- ler as respostas da MU ao 100/10.

Nenhum IP fixo aqui: tudo vem de config/rede.json (decisão de 01/12, WiFi).
"""
