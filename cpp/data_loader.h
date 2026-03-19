// cpp/data_loader.h

#ifndef DATA_LOADER_H
#define DATA_LOADER_H

#include <vector>
#include <string>

struct Weather
{
    std::string location;
    float temperature;
    std::string condition;
};

struct News
{
    std::string title;
    std::string description;
};

void loadData(std::vector<Weather> &weatherList,
              std::vector<News> &newsList);

#endif