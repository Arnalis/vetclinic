from orders.models import Cart

def cart_count(request):
    # Если пользователь авторизован, считаем его корзину из Базы Данных
    if request.user.is_authenticated:
        try:
            cart = Cart.objects.get(client__profile__users_data=request.user)
            count = sum(item.quantity for item in cart.items.all())
        except Cart.DoesNotExist:
            count = 0
    # Если гость, считаем из сессии браузера
    else:
        cart = request.session.get('cart', {})
        count = sum(cart.values())
        
    return {'cart_count': count}