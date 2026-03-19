// cpp/main.cpp

#include "data_loader.h"
#include "graph/graph.h"
#include "graph/algorithms.h"

int main()
{
    std::vector<Weather> weatherList;
    std::vector<News> newsList;

    loadData(weatherList, newsList);

    // Create graph object
    Graph graph(0);

    // TODO: add nodes and edges

    // Call graph algorithms
    bfs(graph, 0);
    dfs(graph, 0);
    kruskal(graph);

    return 0;
}