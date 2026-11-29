#coding:utf-8
import errno
import json
import io
import os
import tempfile
import hashlib
try:
    string_types = (basestring,)
except NameError:
    string_types = (str,)


class UrlManager(object):
    def __init__(self):
        self.new_urls = self.load_progress('new_urls.json')#未爬取URL集合
        self.old_urls = self.load_progress('old_urls.json')#已爬取URL集合
    def has_new_url(self):
        '''
        判断是否有未爬取的URL
        :return:
        '''
        return self.new_url_size()!=0

    def get_new_url(self):
        '''
        获取一个未爬取的URL
        :return:
        '''
        new_url = self.new_urls.pop()
        m = hashlib.md5()
        m.update(new_url.encode("utf-8"))
        self.old_urls.add(m.hexdigest()[8:-8])
        return new_url

    def add_new_url(self,url):
        '''
         将新的URL添加到未爬取的URL集合中
        :param url:单个URL
        :return:
        '''
        if url is None:
            return
        m = hashlib.md5()
        m.update(url.encode('utf-8'))
        url_md5 =  m.hexdigest()[8:-8]
        if url not in self.new_urls and url_md5 not in self.old_urls:
            self.new_urls.add(url)

    def add_new_urls(self,urls):
        '''
        将新的URLS添加到未爬取的URL集合中
        :param urls:url集合
        :return:
        '''
        if urls is None or len(urls)==0:
            return
        for url in urls:
            self.add_new_url(url)

    def new_url_size(self):
        '''
        获取未爬取URL集合的s大小
        :return:
        '''
        return len(self.new_urls)

    def old_url_size(self):
        '''
        获取已经爬取URL集合的大小
        :return:
        '''
        return len(self.old_urls)

    def save_progress(self,path,data):
        '''
        保存进度
        :param path:文件路径
        :param data:数据
        :return:
        '''
        directory = os.path.dirname(os.path.abspath(path))
        fd, temporary_path = tempfile.mkstemp(dir=directory)
        try:
            with os.fdopen(fd, 'wb') as checkpoint:
                checkpoint.write(json.dumps(sorted(data)).encode('utf-8'))
            os.rename(temporary_path, path)
        finally:
            if os.path.exists(temporary_path):
                os.unlink(temporary_path)

    def load_progress(self,path):
        '''
        从本地文件加载进度
        :param path:文件路径
        :return:返回set集合
        '''
        print('[+] 从文件加载进度: %s' % path)
        try:
            with io.open(path, encoding='utf-8') as checkpoint:
                entries = json.load(checkpoint)
        except IOError as error:
            if error.errno != errno.ENOENT:
                raise
            return set()
        if not isinstance(entries, list) or not all(
                isinstance(entry, string_types) for entry in entries):
            raise ValueError('Invalid URL checkpoint: %s' % path)
        return set(entries)
