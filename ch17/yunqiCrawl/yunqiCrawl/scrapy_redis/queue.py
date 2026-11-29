from scrapy.utils.reqser import request_to_dict, request_from_dict

import base64
import json

MAX_REQUEST_BYTES = 16 * 1024 * 1024
REQUEST_CLASSES = {
    'scrapy.http.request.Request',
    'scrapy.http.request.form.FormRequest',
}


def _encode_value(value):
    if isinstance(value, bytes):
        return {'bytes': base64.b64encode(value).decode('ascii')}
    if isinstance(value, dict):
        return {'mapping': [(_encode_value(key), _encode_value(item))
                            for key, item in value.items()]}
    if isinstance(value, tuple):
        return {'tuple': [_encode_value(item) for item in value]}
    if isinstance(value, list):
        return [_encode_value(item) for item in value]
    return value


def _decode_value(value):
    if isinstance(value, list):
        return [_decode_value(item) for item in value]
    if not isinstance(value, dict):
        return value
    if set(value) == {'bytes'}:
        return base64.b64decode(value['bytes'].encode('ascii'))
    if set(value) == {'mapping'}:
        return {_decode_value(key): _decode_value(item)
                for key, item in value['mapping']}
    if set(value) == {'tuple'}:
        return tuple(_decode_value(item) for item in value['tuple'])
    raise ValueError('Invalid Redis request value')


def _check_request_class(request):
    if '_class' in request and request['_class'] not in REQUEST_CLASSES:
        raise ValueError('Unsupported Redis request class')


class Base(object):
    """Per-spider queue/stack base class"""

    def __init__(self, server, spider, key, queue_name):
        """Initialize per-spider redis queue.

        Parameters:
            server -- redis connection
            spider -- spider instance
            key -- key for this queue (e.g. "%(spider)s:queue")
        """
        self.server = server
        self.spider = spider
        self.key = (key % {'spider': queue_name}) + ':json:v1'

    def _encode_request(self, request):
        """Encode a request object"""
        values = request_to_dict(request, self.spider)
        _check_request_class(values)
        payload = json.dumps(_encode_value(values), allow_nan=False).encode('utf-8')
        if len(payload) > MAX_REQUEST_BYTES:
            raise ValueError('Redis request exceeds the size limit')
        return payload

    def _decode_request(self, encoded_request):
        """Decode an request previously encoded"""
        if len(encoded_request) > MAX_REQUEST_BYTES:
            raise ValueError('Redis request exceeds the size limit')
        values = _decode_value(json.loads(encoded_request.decode('utf-8')))
        if not isinstance(values, dict):
            raise ValueError('Invalid Redis request')
        _check_request_class(values)
        return request_from_dict(values, self.spider)

    def __len__(self):
        """Return the length of the queue"""
        raise NotImplementedError

    def push(self, request):
        """Push a request"""
        raise NotImplementedError

    def pop(self, timeout=0):
        """Pop a request"""
        raise NotImplementedError

    def clear(self):
        """Clear queue/stack"""
        self.server.delete(self.key)


class SpiderQueue(Base):
    """Per-spider FIFO queue"""

    def __len__(self):
        """Return the length of the queue"""
        return self.server.llen(self.key)

    def push(self, request):
        """Push a request"""
        self.server.lpush(self.key, self._encode_request(request))

    def pop(self, timeout=0):
        """Pop a request"""
        if timeout > 0:
            data = self.server.brpop(self.key, timeout)
            if isinstance(data, tuple):
                data = data[1]
        else:
            data = self.server.rpop(self.key)
        if data:
            return self._decode_request(data)


class SpiderPriorityQueue(Base):
    """Per-spider priority queue abstraction using redis' sorted set"""

    def __len__(self):
        """Return the length of the queue"""
        return self.server.zcard(self.key)

    def push(self, request):
        """Push a request"""
        data = self._encode_request(request)
        pairs = {data: -request.priority}
        self.server.zadd(self.key, **pairs)

    def pop(self, timeout=0):
        """
        Pop a request
        timeout not support in this queue class
        """
        # use atomic range/remove using multi/exec
        pipe = self.server.pipeline()
        pipe.multi()
        pipe.zrange(self.key, 0, 0).zremrangebyrank(self.key, 0, 0)
        results, count = pipe.execute()
        if results:
            return self._decode_request(results[0])


class SpiderStack(Base):
    """Per-spider stack"""

    def __len__(self):
        """Return the length of the stack"""
        return self.server.llen(self.key)

    def push(self, request):
        """Push a request"""
        self.server.lpush(self.key, self._encode_request(request))

    def pop(self, timeout=0):
        """Pop a request"""
        if timeout > 0:
            data = self.server.blpop(self.key, timeout)
            if isinstance(data, tuple):
                data = data[1]
        else:
            data = self.server.lpop(self.key)

        if data:
            return self._decode_request(data)


__all__ = ['SpiderQueue', 'SpiderPriorityQueue', 'SpiderStack']
